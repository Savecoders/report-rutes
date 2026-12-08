"""ChromaDB cosine-similarity collection builders for 'normativa' and 'lugares'."""

from __future__ import annotations

import math
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from langchain_core.documents import Document

from ruta_patrimonial.domain.models import KbChunk, PoiRecord

NORMATIVA_COLLECTION = "normativa"
LUGARES_COLLECTION = "lugares"
COSINE_METADATA = {"hnsw:space": "cosine"}

_RETRY_IN_RE = re.compile(r"retry\s+in\s+(\d+(?:\.\d+)?)\s*s", re.IGNORECASE)
_RETRY_DELAY_RE = re.compile(r"retryDelay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s", re.IGNORECASE)
_ZERO_LIMIT_RE = re.compile(r"\blimit:\s*0\b", re.IGNORECASE)


def _is_rate_limit_error(exc: BaseException) -> bool:
    text = str(exc)
    return "429" in text or "RESOURCE_EXHAUSTED" in text


def _is_zero_quota_error(exc: BaseException) -> bool:
    return bool(_ZERO_LIMIT_RE.search(str(exc)))


def parse_retry_delay_seconds(
    exc: BaseException,
    *,
    default_s: float = 62.0,
    cushion_s: int = 2,
) -> float:
    """Extract retry delay (in seconds) from a Gemini 429 error plus a small safety cushion."""
    text = str(exc)
    for pattern in (_RETRY_IN_RE, _RETRY_DELAY_RE):
        match = pattern.search(text)
        if match:
            return float(math.ceil(float(match.group(1))) + cushion_s)
    return float(default_s)


def _add_batch_with_retry(
    store: Any,
    collection_name: str,
    docs: list[Document],
    ids: list[str],
    *,
    max_retries: int,
    sleep_fn: Callable[[float], None],
    progress_fn: Callable[[str], None] | None,
) -> None:
    attempt = 0
    while True:
        try:
            store.add_documents(documents=docs, ids=ids)
            return
        except Exception as exc:
            if not _is_rate_limit_error(exc) or _is_zero_quota_error(exc) or attempt >= max_retries:
                raise
            attempt += 1
            delay_s = parse_retry_delay_seconds(exc)
            if progress_fn is not None:
                progress_fn(
                    f"[chroma] {collection_name}: 429 límite por minuto alcanzado "
                    f"(intento {attempt}/{max_retries}); esperando {delay_s:.0f}s..."
                )
            sleep_fn(delay_s)


def _sync_collection(
    client: Any,
    chroma_cls: Any,
    collection_name: str,
    ids: list[str],
    docs: list[Document],
    embedding_function: Any,
    *,
    batch_size: int,
    force_rebuild: bool,
    max_retries: int,
    sleep_fn: Callable[[float], None],
    progress_fn: Callable[[str], None] | None,
) -> int:
    existing_names = {c.name for c in client.list_collections()}
    if collection_name in existing_names:
        existing_meta = client.get_collection(collection_name).metadata or {}
        if force_rebuild or existing_meta.get("hnsw:space") != "cosine":
            client.delete_collection(collection_name)

    store = chroma_cls(
        client=client,
        collection_name=collection_name,
        embedding_function=embedding_function,
        collection_metadata=COSINE_METADATA,
    )

    present_ids = set(store._collection.get(include=[])["ids"])
    pending = [
        (doc_id, doc) for doc_id, doc in zip(ids, docs, strict=True) if doc_id not in present_ids
    ]

    if not pending:
        if progress_fn is not None:
            progress_fn(f"[chroma] {collection_name}: ya indexada ({len(present_ids)}/{len(ids)}).")
        return len(present_ids)

    if progress_fn is not None and present_ids:
        progress_fn(
            f"[chroma] {collection_name}: reanudando ({len(present_ids)} existentes, "
            f"{len(pending)} pendientes)..."
        )

    indexed = len(present_ids)
    step = max(1, batch_size)
    for start in range(0, len(pending), step):
        chunk = pending[start : start + step]
        chunk_ids = [cid for cid, _ in chunk]
        chunk_docs = [cdoc for _, cdoc in chunk]
        _add_batch_with_retry(
            store,
            collection_name,
            chunk_docs,
            chunk_ids,
            max_retries=max_retries,
            sleep_fn=sleep_fn,
            progress_fn=progress_fn,
        )
        indexed += len(chunk)
        if progress_fn is not None:
            progress_fn(f"[chroma] {collection_name}: {indexed}/{len(ids)} documentos indexados.")

    return int(store._collection.count())


def build_poi_embedding_text(poi: PoiRecord) -> str:
    """Build semantic text to embed for a POI strictly WITHOUT LATITUD/LONGITUD."""
    parts = [
        f"Nombre: {poi.name}",
        f"Tipo: {poi.poi_type.replace('_', ' ')}",
        f"Categoría: {poi.category_raw}",
        f"Parroquia: {poi.parish}",
        f"Descripción: {poi.description}",
    ]
    if poi.aliases:
        parts.append(f"También conocido como: {', '.join(poi.aliases)}")
    return "\n".join(parts)


def build_poi_documents(records: list[PoiRecord]) -> tuple[list[str], list[Document]]:
    """Convert PoiRecords into Chroma Documents with coordinates stored ONLY in metadata."""
    ids: list[str] = []
    docs: list[Document] = []
    for poi in records:
        metadata: dict[str, Any] = {
            "id": poi.id,
            "nombre": poi.name,
            "poi_type": poi.poi_type,
            "categoria": poi.category_raw,
            "parroquia": poi.parish,
            "lat": float(poi.lat),
            "lon": float(poi.lon),
            "in_graph_bbox": bool(poi.in_graph_bbox),
            "in_historic_center": bool(poi.in_historic_center),
            "duration_min": int(poi.duration_min),
            "price_usd": float(poi.price_usd),
            "is_large_museum": bool(poi.is_large_museum),
            "is_lunch_spot": bool(poi.is_lunch_spot),
            "indoor": bool(poi.indoor),
            "slope_zone": bool(poi.slope_zone),
            "pets_allowed": "unknown" if poi.pets_allowed is None else str(poi.pets_allowed).lower(),
            "horario_raw": poi.schedule.raw_text,
            "duplicate_of": poi.duplicate_of or "",
        }
        ids.append(poi.id)
        docs.append(Document(page_content=build_poi_embedding_text(poi), metadata=metadata))
    return ids, docs


def build_kb_documents(chunks: list[KbChunk]) -> tuple[list[str], list[Document]]:
    """Convert numbered knowledge-base sections into Chroma Documents with exact citations."""
    ids: list[str] = []
    docs: list[Document] = []
    for chunk in chunks:
        ids.append(chunk.chunk_id)
        docs.append(
            Document(
                page_content=chunk.content,
                metadata={
                    "chunk_id": chunk.chunk_id,
                    "source_file": chunk.source_file,
                    "document_title": chunk.document_title,
                    "section_number": int(chunk.section_number),
                    "section_title": chunk.section_title,
                    "citation": chunk.citation,
                },
            )
        )
    return ids, docs


def rebuild_chroma_collections(
    persist_dir: Path,
    kb_chunks: list[KbChunk],
    poi_records: list[PoiRecord],
    embedding_function: Any,
    *,
    batch_size: int = 20,
    force_rebuild: bool = False,
    max_retries: int = 5,
    sleep_fn: Callable[[float], None] = time.sleep,
    progress_fn: Callable[[str], None] | None = None,
) -> dict[str, int]:
    """Build or resume both cosine-metric Chroma collections with 429 rate-limit retries.

    By default (`force_rebuild=False`), document IDs already persisted on disk are skipped so
    Free Tier Gemini RPM caps (e.g., 100 embed items/min) never discard completed batches.
    """
    import chromadb
    from langchain_chroma import Chroma

    persist_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(persist_dir))

    kb_ids, kb_docs = build_kb_documents(kb_chunks)
    norm_count = _sync_collection(
        client,
        Chroma,
        NORMATIVA_COLLECTION,
        kb_ids,
        kb_docs,
        embedding_function,
        batch_size=batch_size,
        force_rebuild=force_rebuild,
        max_retries=max_retries,
        sleep_fn=sleep_fn,
        progress_fn=progress_fn,
    )

    poi_ids, poi_docs = build_poi_documents(poi_records)
    poi_count = _sync_collection(
        client,
        Chroma,
        LUGARES_COLLECTION,
        poi_ids,
        poi_docs,
        embedding_function,
        batch_size=batch_size,
        force_rebuild=force_rebuild,
        max_retries=max_retries,
        sleep_fn=sleep_fn,
        progress_fn=progress_fn,
    )

    return {
        NORMATIVA_COLLECTION: norm_count,
        LUGARES_COLLECTION: poi_count,
    }
