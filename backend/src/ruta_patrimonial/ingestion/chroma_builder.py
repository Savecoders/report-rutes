"""ChromaDB cosine-similarity collection builders for 'normativa' and 'lugares'."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from langchain_core.documents import Document

from ruta_patrimonial.domain.models import KbChunk, PoiRecord

NORMATIVA_COLLECTION = "normativa"
LUGARES_COLLECTION = "lugares"
COSINE_METADATA = {"hnsw:space": "cosine"}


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
) -> dict[str, int]:
    """Idempotently rebuild both cosine-metric Chroma collections."""
    import chromadb
    from langchain_chroma import Chroma

    persist_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(persist_dir))

    for name in (NORMATIVA_COLLECTION, LUGARES_COLLECTION):
        existing = [c.name for c in client.list_collections()]
        if name in existing:
            client.delete_collection(name)

    norm_store = Chroma(
        client=client,
        collection_name=NORMATIVA_COLLECTION,
        embedding_function=embedding_function,
        collection_metadata=COSINE_METADATA,
    )
    kb_ids, kb_docs = build_kb_documents(kb_chunks)
    norm_store.add_documents(documents=kb_docs, ids=kb_ids)

    poi_store = Chroma(
        client=client,
        collection_name=LUGARES_COLLECTION,
        embedding_function=embedding_function,
        collection_metadata=COSINE_METADATA,
    )
    poi_ids, poi_docs = build_poi_documents(poi_records)
    # Batch adds to respect API rate limits cleanly
    batch_size = 30
    for start in range(0, len(poi_docs), batch_size):
        poi_store.add_documents(
            documents=poi_docs[start : start + batch_size],
            ids=poi_ids[start : start + batch_size],
        )

    return {
        NORMATIVA_COLLECTION: len(kb_docs),
        LUGARES_COLLECTION: len(poi_docs),
    }
