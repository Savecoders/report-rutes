"""Hybrid retrieval for Normativa (RAG) and Lugares (Chroma cosine + BM25 + aliases)."""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from rank_bm25 import BM25Okapi
from rapidfuzz import fuzz

from ruta_patrimonial.domain.constants import (
    DEFAULT_LUGARES_TOP_K,
    DEFAULT_NORMATIVA_TOP_K,
    DISAMBIGUATION_DELTA,
    MIN_INTEREST_THRESHOLD,
    NORMATIVA_MIN_SIMILARITY,
)
from ruta_patrimonial.domain.models import KbChunk, PoiRecord
from ruta_patrimonial.ingestion.overrides import AMBIGUOUS_GROUPS, UNLISTED_PLACE_NOTES

_SPANISH_STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "al", "algo", "ante", "bajo", "bien", "como", "con", "contra", "cual", "cuales",
        "cuando", "cuanto", "de", "del", "desde", "donde", "dos", "el", "ella", "en", "entre",
        "era", "es", "esa", "ese", "eso", "esta", "estar", "este", "esto", "estoy", "fue",
        "hay", "hola", "la", "las", "le", "les", "lo", "los", "mas", "me", "mejor", "mi",
        "mis", "muy", "no", "nos", "o", "para", "pero", "por", "porque", "puedo", "que",
        "quien", "quiero", "se", "sea", "segun", "si", "sin", "sobre", "son", "su", "sus",
        "tambien", "te", "tengo", "ti", "tiene", "toda", "todo", "todos", "tu", "un", "una",
        "unas", "uno", "unos", "ver", "y", "ya", "yo", "dentro", "ir", "cerca", "centro",
        "historico", "quito", "lugar", "lugares", "sitio", "sitios",
    }
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Simple domain expansion synonyms for crisp Spanish recall in offline BM25 mode
_CATEGORY_ALIASES: dict[str, str] = {
    "teatro": "teatro",
    "teatros": "teatro",
    "iglesia": "iglesia_convento",
    "iglesias": "iglesia_convento",
    "convento": "iglesia_convento",
    "conventos": "iglesia_convento",
    "museo": "museo_pequeno",
    "museos": "museo_pequeno",
    "museo_pequeno": "museo_pequeno",
    "museos_pequenos": "museo_pequeno",
    "museo_grande": "museo_grande",
    "museos_grandes": "museo_grande",
    "plaza": "plaza",
    "plazas": "plaza",
    "mercado": "mercado",
    "mercados": "mercado",
    "basilica": "basilica",
    "monumento": "monumento",
    "centro_cultural": "centro_cultural",
}


def normalize_text(text: str) -> str:
    stripped = "".join(
        ch for ch in unicodedata.normalize("NFD", text or "") if unicodedata.category(ch) != "Mn"
    )
    return re.sub(r"\s+", " ", stripped.lower()).strip()


def tokenize(text: str) -> list[str]:
    norm = normalize_text(text)
    tokens = _TOKEN_RE.findall(norm)
    return [t for t in tokens if len(t) > 1 and t not in _SPANISH_STOPWORDS]


def normalize_excluded_types(raw_types: list[str] | None) -> set[str]:
    out: set[str] = set()
    for raw in raw_types or []:
        key = normalize_text(raw).replace(" ", "_")
        if key in {"museo", "museos"}:
            out.update({"museo_pequeno", "museo_grande"})
        elif key in _CATEGORY_ALIASES:
            out.add(_CATEGORY_ALIASES[key])
        elif key:
            out.add(key)
    return out


@dataclass(slots=True)
class KbSearchHit:
    chunk: KbChunk
    score: float


@dataclass(slots=True)
class PoiSearchHit:
    poi: PoiRecord
    similarity: float
    match_source: str  # "chroma_cosine" | "alias_exact" | "hybrid_bm25"


@dataclass(slots=True)
class PoiSearchResponse:
    backend: str
    results: list[PoiSearchHit] = field(default_factory=list)
    needs_disambiguation: bool = False
    disambiguation_reason: str | None = None
    disambiguation_options: list[PoiSearchHit] = field(default_factory=list)
    unlisted_notes: list[str] = field(default_factory=list)
    outside_bbox_hits: list[PoiSearchHit] = field(default_factory=list)


class HybridRetriever:
    """Combines ChromaDB cosine similarity (when available) with BM25, aliases, and fuzzy match."""

    def __init__(
        self,
        catalog: list[PoiRecord],
        kb_chunks: list[KbChunk],
        normativa_store: Any | None = None,
        lugares_store: Any | None = None,
    ) -> None:
        self.catalog = catalog
        self.by_id: dict[str, PoiRecord] = {p.id: p for p in catalog}
        self.kb_chunks = kb_chunks
        self.kb_by_id: dict[str, KbChunk] = {c.chunk_id: c for c in kb_chunks}
        self.normativa_store = normativa_store
        self.lugares_store = lugares_store

        # Build BM25 indices offline for hybrid boost & keyless fallback
        self._kb_tokens = [tokenize(c.content) for c in kb_chunks]
        self._kb_bm25 = BM25Okapi(self._kb_tokens) if self._kb_tokens else None

        self._poi_docs = [
            f"{p.name} {p.poi_type.replace('_', ' ')} {p.category_raw} "
            f"{p.description} {' '.join(p.aliases)}"
            for p in catalog
        ]
        self._poi_tokens = [tokenize(t) for t in self._poi_docs]
        self._poi_bm25 = BM25Okapi(self._poi_tokens) if self._poi_tokens else None

        # Pre-index normalized exact names & aliases
        self._alias_index: dict[str, list[str]] = {}
        for p in catalog:
            for label in (p.name, *p.aliases):
                key = normalize_text(label)
                if key:
                    self._alias_index.setdefault(key, [])
                    if p.id not in self._alias_index[key]:
                        self._alias_index[key].append(p.id)

    def search_normativa(
        self,
        query: str,
        top_k: int = DEFAULT_NORMATIVA_TOP_K,
        min_similarity: float = NORMATIVA_MIN_SIMILARITY,
    ) -> tuple[list[KbSearchHit], str]:
        """Search numbered knowledge-base sections returning grounded hits or empty list."""
        if self.normativa_store is not None:
            raw_hits = self.normativa_store.similarity_search_with_relevance_scores(query, k=top_k)
            hits: list[KbSearchHit] = []
            for doc, score in raw_hits:
                cid = str(doc.metadata.get("chunk_id", ""))
                chunk = self.kb_by_id.get(cid)
                sim = max(0.0, min(1.0, float(score)))
                if chunk is not None and sim >= min_similarity:
                    hits.append(KbSearchHit(chunk=chunk, score=round(sim, 4)))
            return hits, "chroma_cosine"

        # Offline BM25 fallback with strict content-token overlap check
        q_tokens = tokenize(query)
        if not q_tokens or self._kb_bm25 is None:
            return [], "offline_bm25_fallback"

        scores = self._kb_bm25.get_scores(q_tokens)
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)
        hits = []
        for idx, raw_score in ranked[:top_k]:
            if raw_score <= 0.8:
                continue
            chunk_tokens = set(self._kb_tokens[idx])
            overlap = [t for t in q_tokens if t in chunk_tokens]
            if not overlap:
                continue
            # Smooth mapping of BM25 score into [0, 1]
            calibrated = 1.0 - math.exp(-raw_score / 3.0)
            if calibrated >= min_similarity:
                hits.append(KbSearchHit(chunk=self.kb_chunks[idx], score=round(calibrated, 4)))
        return hits, "offline_bm25_fallback"

    def _alias_and_fuzzy_scores(self, query: str) -> dict[str, float]:
        q_norm = normalize_text(query)
        boosts: dict[str, float] = {}
        if not q_norm:
            return boosts

        # Exact alias / official name match
        for key, ids in self._alias_index.items():
            if q_norm == key or (len(key) >= 6 and key in q_norm):
                for pid in ids:
                    boosts[pid] = max(boosts.get(pid, 0.0), 0.96)

        # Fuzzy match over official names and aliases (mitigates typos like 'Mueso')
        for poi in self.catalog:
            for label in (poi.name, *poi.aliases):
                ln = normalize_text(label)
                if not ln:
                    continue
                ratio = fuzz.token_set_ratio(q_norm, ln) / 100.0
                wr = fuzz.ratio(q_norm, ln) / 100.0
                if wr >= 0.82:
                    boosts[poi.id] = max(boosts.get(poi.id, 0.0), round(0.82 + 0.15 * wr, 4))
                elif ratio >= 0.90 and len(q_norm) >= 6 and abs(len(q_norm) - len(ln)) <= 12:
                    boosts[poi.id] = max(boosts.get(poi.id, 0.0), round(0.84 * ratio, 4))
        return boosts

    def search_lugares(
        self,
        query: str,
        top_k: int = DEFAULT_LUGARES_TOP_K,
        excluded_categories: list[str] | None = None,
        only_historic_center: bool = True,
        pets_allowed: bool | None = None,
        pointed_lookup: bool = False,
        min_similarity: float = MIN_INTEREST_THRESHOLD,
    ) -> PoiSearchResponse:
        """Hybrid POI search with Quito alias boost, negation filters, and disambiguation."""
        q_norm = normalize_text(query)
        excluded_set = normalize_excluded_types(excluded_categories)

        # Check unlisted places cited in user text (La Ronda, Carondelet, Plaza San Francisco)
        unlisted_notes = [
            note for key, note in UNLISTED_PLACE_NOTES.items() if key in q_norm
        ]

        # Check explicit homonym disambiguation groups for pointed lookups
        if pointed_lookup:
            for group_key, (reason, group_ids) in AMBIGUOUS_GROUPS.items():
                if group_key in q_norm and not any(
                    spec in q_norm
                    for spec in (
                        "convento", "museo", "mercado", "plaza", "iglesia",
                        "monasterio", "fray", "pedro", "miguel", "carmen alto", "carmen bajo",
                    )
                ):
                    options = [
                        PoiSearchHit(poi=self.by_id[pid], similarity=0.90, match_source="alias_exact")
                        for pid in group_ids
                        if pid in self.by_id
                    ]
                    return PoiSearchResponse(
                        backend="alias_disambiguation",
                        results=options,
                        needs_disambiguation=True,
                        disambiguation_reason=reason,
                        disambiguation_options=options,
                        unlisted_notes=unlisted_notes,
                    )

        # Base semantic scores: Chroma cosine if mounted, else calibrated BM25
        base_scores: dict[str, float] = {}
        backend_label = "offline_bm25_fallback"

        if self.lugares_store is not None:
            backend_label = "chroma_cosine+hybrid"
            fetch_k = min(len(self.catalog), max(top_k * 3, 40))
            for doc, score in self.lugares_store.similarity_search_with_relevance_scores(
                query, k=fetch_k
            ):
                pid = str(doc.metadata.get("id", ""))
                if pid in self.by_id:
                    base_scores[pid] = max(0.0, min(1.0, float(score)))
        elif self._poi_bm25 is not None:
            q_tokens = tokenize(query)
            if q_tokens:
                raw_scores = self._poi_bm25.get_scores(q_tokens)
                max_s = float(max(raw_scores)) if len(raw_scores) else 0.0
                if max_s > 0:
                    for idx, s in enumerate(raw_scores):
                        if s > 0:
                            # Combine relative and absolute BM25 strength in [0.25, 0.90]
                            cal = 0.30 + 0.58 * (float(s) / max_s) * (1.0 - math.exp(-float(s) / 2.2))
                            base_scores[self.catalog[idx].id] = round(cal, 4)

        alias_scores = self._alias_and_fuzzy_scores(query)
        all_ids = set(base_scores.keys()) | set(alias_scores.keys())

        results: list[PoiSearchHit] = []
        outside_bbox: list[PoiSearchHit] = []

        for pid in all_ids:
            poi = self.by_id[pid]
            if poi.duplicate_of:
                continue
            if poi.poi_type in excluded_set:
                continue
            if pets_allowed is True and poi.pets_allowed is not True:
                continue
            if pets_allowed is False and poi.pets_allowed is True:
                continue

            sem = base_scores.get(pid, 0.0)
            ali = alias_scores.get(pid, 0.0)
            if ali >= sem and ali > 0:
                score = ali
                src = "alias_exact"
            else:
                score = sem
                src = "chroma_cosine" if self.lugares_store is not None else "hybrid_bm25"

            if score < min_similarity:
                continue

            hit = PoiSearchHit(poi=poi, similarity=round(score, 4), match_source=src)
            if not poi.in_graph_bbox:
                outside_bbox.append(hit)
                if only_historic_center:
                    continue
            elif only_historic_center and not poi.in_historic_center:
                continue
            results.append(hit)

        results.sort(key=lambda h: (-h.similarity, h.poi.id))
        outside_bbox.sort(key=lambda h: (-h.similarity, h.poi.id))
        top_results = results[:top_k]

        # Score-proximity disambiguation for pointed lookups (Lineamientos §4.5)
        needs_disamb = False
        disamb_reason: str | None = None
        disamb_opts: list[PoiSearchHit] = []
        if pointed_lookup and len(top_results) >= 2:
            gap = top_results[0].similarity - top_results[1].similarity
            if gap <= DISAMBIGUATION_DELTA and top_results[0].similarity < 0.95:
                needs_disamb = True
                disamb_reason = (
                    f"Los dos resultados más cercanos tienen similitud muy parecida "
                    f"({top_results[0].similarity:.2f} vs. {top_results[1].similarity:.2f})."
                )
                disamb_opts = top_results[:3]

        return PoiSearchResponse(
            backend=backend_label,
            results=top_results,
            needs_disambiguation=needs_disamb,
            disambiguation_reason=disamb_reason,
            disambiguation_options=disamb_opts,
            unlisted_notes=unlisted_notes,
            outside_bbox_hits=outside_bbox[:5],
        )

    def resolve_single_poi(self, name_or_id: str) -> PoiRecord | None:
        """Deterministically resolve an ATR-XXX ID, exact name, alias, or close fuzzy match."""
        if not name_or_id:
            return None
        cleaned = name_or_id.strip()
        if cleaned.upper() in self.by_id:
            return self.by_id[cleaned.upper()]
        key = normalize_text(cleaned)
        if key in self._alias_index:
            return self.by_id[self._alias_index[key][0]]
        best_poi: PoiRecord | None = None
        best_ratio = 0.0
        for poi in self.catalog:
            for label in (poi.name, *poi.aliases):
                r = fuzz.ratio(key, normalize_text(label))
                if r > best_ratio:
                    best_ratio = r
                    best_poi = poi
        return best_poi if best_ratio >= 80.0 else None
