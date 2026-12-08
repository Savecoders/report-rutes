"""Experiment 03 (Class 4): Semantic search failure modes and hybrid mitigation.

Evaluates 7 classic failure cases on Quito's Historic Center catalog:
  1. Popular alias: "Museo de Cera" -> ATR-009 (Museo Alberto Mena Caamaño)
  2. Unlisted landmark: "Carondelet" -> explicit note pointing to ATR-148
  3. Geoportal typo: "Yaku Museo del Agua" vs ficha "Yaku Parque Mueso del Agua" (ATR-031)
  4. Article mismatch: "Iglesia de la Compañía de Jesús" vs "Iglesia Compañía de Jesús" (ATR-085)
  5. Homonym ambiguity: "San Francisco" -> disambiguation across ATR-094, ATR-023, ATR-131
  6. Unlisted street: "La Ronda" -> explicit note + wheelchair warning (Rec §6)
  7. Negative preference: "historia colonial sin teatros" -> explicit exclusion of 'teatro'

Compares a naive baseline (raw substring + unboosted BM25 without aliases/fuzzy/negations)
against HybridRetriever (Chroma cosine when --live and built, or calibrated BM25 + aliases
+ RapidFuzz + disambiguation + negative category filtering).

Usage:
    cd backend && uv run python ../experiments/03_semantic_failures.py
    cd backend && uv run python ../experiments/03_semantic_failures.py --live
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi

from ruta_patrimonial.agents.retrieval import HybridRetriever, normalize_text, tokenize
from ruta_patrimonial.config import get_settings
from ruta_patrimonial.domain.models import PoiRecord
from ruta_patrimonial.ingestion.chroma_builder import COSINE_METADATA, LUGARES_COLLECTION
from ruta_patrimonial.ingestion.fichas_parser import load_catalog_json
from ruta_patrimonial.ingestion.kb_chunker import chunk_knowledge_base

RESULTS_PATH = Path(__file__).resolve().parent / "results" / "03_semantic_failures.md"


@dataclass(frozen=True, slots=True)
class CaseResult:
    case_id: str
    query: str
    failure_type: str
    naive_summary: str
    naive_passed: bool
    hybrid_summary: str
    hybrid_passed: bool


class NaiveBaselineRetriever:
    """Deliberately minimal retriever: exact normalized substring on official name + raw BM25
    over name/description WITHOUT Quito aliases, fuzzy matching, disambiguation, or negations."""

    def __init__(self, catalog: list[PoiRecord]) -> None:
        self.ch_pois = [p for p in catalog if p.in_historic_center and p.duplicate_of is None]
        self._tokens = [tokenize(f"{p.name} {p.description}") for p in self.ch_pois]
        self._bm25 = BM25Okapi(self._tokens)

    def exact_name_substring(self, query: str) -> list[PoiRecord]:
        qn = normalize_text(query)
        return [p for p in self.ch_pois if qn in normalize_text(p.name)]

    def top_bm25(self, query: str, k: int = 5) -> list[tuple[PoiRecord, float]]:
        q_tok = tokenize(query)
        if not q_tok:
            return []
        scores = self._bm25.get_scores(q_tok)
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)
        return [(self.ch_pois[i], float(s)) for i, s in ranked[:k] if s > 0]


def _maybe_load_lugares_chroma(use_live: bool) -> Any | None:
    if not use_live:
        return None
    settings = get_settings()
    if not settings.google_api_key or not settings.resolved_chroma_dir.exists():
        return None
    try:
        import chromadb
        from langchain_chroma import Chroma
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        client = chromadb.PersistentClient(path=str(settings.resolved_chroma_dir))
        if LUGARES_COLLECTION not in {c.name for c in client.list_collections()}:
            return None
        emb = GoogleGenerativeAIEmbeddings(
            model=settings.gemini_embedding_model,
            google_api_key=settings.google_api_key,
        )
        return Chroma(
            client=client,
            collection_name=LUGARES_COLLECTION,
            embedding_function=emb,
            collection_metadata=COSINE_METADATA,
        )
    except Exception:
        return None


def evaluate_cases(naive: NaiveBaselineRetriever, hybrid: HybridRetriever) -> list[CaseResult]:
    results: list[CaseResult] = []

    # 1. Popular alias: Museo de Cera -> ATR-009
    q1 = "Museo de Cera"
    n1_sub = naive.exact_name_substring(q1)
    n1_bm = naive.top_bm25(q1, k=3)
    n1_top = n1_bm[0][0] if n1_bm else None
    n1_ok = bool(n1_sub and n1_sub[0].id == "ATR-009") or (n1_top is not None and n1_top.id == "ATR-009")
    n1_msg = (
        f"Substring: {len(n1_sub)}; BM25 top-1: `{n1_top.id}` ({n1_top.name})"
        if n1_top
        else "0 coincidencias (ni substring ni BM25)"
    )
    h1 = hybrid.search_lugares(q1, top_k=3, pointed_lookup=True)
    h1_ok = bool(h1.results and h1.results[0].poi.id == "ATR-009")
    h1_msg = (
        f"`{h1.results[0].poi.id}` ({h1.results[0].poi.name}, sim={h1.results[0].similarity:.2f}, "
        f"`{h1.results[0].match_source}`)"
        if h1.results
        else "Sin resultados"
    )
    results.append(CaseResult("F1", q1, "Nombre popular / alias local", n1_msg, n1_ok, h1_msg, h1_ok))

    # 2. Unlisted landmark: Carondelet
    q2 = "Carondelet"
    n2_sub = naive.exact_name_substring(q2)
    n2_bm = naive.top_bm25(q2, k=3)
    n2_msg = (
        f"Sin aviso de ausencia; BM25 devuelve `{n2_bm[0][0].id}` ({n2_bm[0][0].name})"
        if n2_bm
        else f"Substring: {len(n2_sub)}; sin aviso de ficha inexistente"
    )
    h2 = hybrid.search_lugares(q2, top_k=3, pointed_lookup=True)
    h2_ok = any("Carondelet" in note and "ATR-148" in note for note in h2.unlisted_notes)
    h2_msg = (
        "Nota explícita (`unlisted_notes`): sin ficha propia → remite a Plaza Grande (`ATR-148`)"
        if h2_ok
        else "Sin nota de ausencia"
    )
    results.append(CaseResult("F2", q2, "Entidad sin ficha propia", n2_msg, False, h2_msg, h2_ok))

    # 3. Real Geoportal typo: "Yaku Museo del Agua" vs ficha "Yaku Parque Mueso del Agua"
    q3 = "Yaku Museo del Agua"
    n3_sub = naive.exact_name_substring(q3)
    n3_bm = naive.top_bm25(q3, k=3)
    n3_has_sub = any(p.id == "ATR-031" for p in n3_sub)
    n3_msg = (
        f"Substring falla (`0` hits por typo `Mueso` en ficha); "
        f"BM25 top-1: `{n3_bm[0][0].id}` ({n3_bm[0][0].name}, score={n3_bm[0][1]:.2f})"
        if n3_bm
        else "0 coincidencias"
    )
    h3 = hybrid.search_lugares(q3, top_k=3, pointed_lookup=True)
    h3_ok = bool(h3.results and h3.results[0].poi.id == "ATR-031" and h3.results[0].similarity >= 0.85)
    h3_msg = (
        f"`{h3.results[0].poi.id}` ({h3.results[0].poi.name}, sim={h3.results[0].similarity:.2f}, "
        f"`{h3.results[0].match_source}`)"
        if h3.results
        else "Sin resultados"
    )
    results.append(
        CaseResult("F3", q3, "Error tipográfico en ficha (`Mueso`)", n3_msg, n3_has_sub, h3_msg, h3_ok)
    )

    # 4. Article mismatch: "Iglesia de la Compañía de Jesús" vs official "Iglesia Compañía de Jesús"
    q4 = "Iglesia de la Compañía de Jesús"
    n4_sub = naive.exact_name_substring(q4)
    n4_sub_official = naive.exact_name_substring("Iglesia Compañía de Jesús")
    n4_ok = len(n4_sub) > 0
    n4_msg = (
        f"Substring con «de la»: `{len(n4_sub)}` hits (sin «de la»: `{len(n4_sub_official)}` hit)"
    )
    h4 = hybrid.search_lugares(q4, top_k=3, pointed_lookup=True)
    h4_ok = bool(h4.results and h4.results[0].poi.id == "ATR-085" and h4.results[0].similarity >= 0.90)
    h4_msg = (
        f"`{h4.results[0].poi.id}` ({h4.results[0].poi.name}, sim={h4.results[0].similarity:.2f}, "
        f"`{h4.results[0].match_source}`)"
        if h4.results
        else "Sin resultados"
    )
    results.append(
        CaseResult(
            "F4",
            q4,
            "Variación de artículo («de la»)",
            n4_msg,
            n4_ok,
            h4_msg,
            h4_ok,
        )
    )

    # 5. Homonym ambiguity: "San Francisco"
    q5 = "San Francisco"
    n5_bm = naive.top_bm25(q5, k=3)
    n5_ids = ", ".join(f"`{p.id}`" for p, _ in n5_bm)
    n5_msg = f"Sin alerta de ambigüedad; elige top-1 arbitrario ({n5_ids})"
    h5 = hybrid.search_lugares(q5, top_k=5, pointed_lookup=True)
    opt_ids = [o.poi.id for o in h5.disambiguation_options]
    h5_ok = h5.needs_disambiguation and set(opt_ids) == {"ATR-094", "ATR-023", "ATR-131"}
    h5_msg = (
        f"`needs_disambiguation=True` → 3 opciones: {', '.join(f'`{i}`' for i in opt_ids)}"
        if h5_ok
        else f"`needs_disambiguation={h5.needs_disambiguation}` ({opt_ids})"
    )
    results.append(
        CaseResult("F5", q5, "Homonimia / ambigüedad", n5_msg, False, h5_msg, h5_ok)
    )

    # 6. Unlisted street: "La Ronda"
    q6 = "La Ronda"
    n6_bm = naive.top_bm25(q6, k=3)
    n6_msg = (
        f"Sin aviso de ausencia; BM25 devuelve `{n6_bm[0][0].id}` ({n6_bm[0][0].name})"
        if n6_bm
        else "0 hits y sin advertencia de accesibilidad (Rec §6)"
    )
    h6 = hybrid.search_lugares(q6, top_k=3, pointed_lookup=True)
    h6_ok = any("La Ronda" in note and "movilidad reducida" in note for note in h6.unlisted_notes)
    h6_msg = (
        "Nota explícita (`unlisted_notes`): sin ficha propia + advertencia movilidad reducida (Rec §6)"
        if h6_ok
        else "Sin nota de ausencia"
    )
    results.append(
        CaseResult("F6", q6, "Calle citada en normativa sin ficha", n6_msg, False, h6_msg, h6_ok)
    )

    # 7. Negative preference query: "historia colonial sin teatros"
    q7 = "historia colonial sin teatros"
    n7_bm = naive.top_bm25(q7, k=10)
    n7_theaters = [p.id for p, _ in n7_bm if p.poi_type == "teatro"]
    n7_msg = (
        f"Contamina top-10 con teatros: {', '.join(f'`{i}`' for i in n7_theaters)} "
        "(la palabra «teatros» suma similitud)"
        if n7_theaters
        else "0 teatros en top-10 (sin filtro explícito garantizado)"
    )
    h7 = hybrid.search_lugares(q7, top_k=12, excluded_categories=["teatro"])
    h7_theaters = [h.poi.id for h in h7.results if h.poi.poi_type == "teatro"]
    h7_ok = len(h7.results) > 0 and len(h7_theaters) == 0
    h7_msg = (
        f"`{len(h7.results)}` resultados, **0 teatros** (`excluded_categories=['teatro']`)"
        if h7_ok
        else f"Teatros filtrados fallaron: {h7_theaters}"
    )
    results.append(
        CaseResult(
            "F7",
            q7,
            "Negación semántica («sin teatros»)",
            n7_msg,
            len(n7_theaters) == 0,
            h7_msg,
            h7_ok,
        )
    )

    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate semantic search failure mitigations.")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Attach persisted Chroma 'lugares' collection if built and GOOGLE_API_KEY is set.",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    catalog = load_catalog_json(settings.derived_dir / "catalog_enriched.json")
    kb_chunks = chunk_knowledge_base(settings.kb_dir)
    lugares_store = _maybe_load_lugares_chroma(args.live)

    naive = NaiveBaselineRetriever(catalog)
    hybrid = HybridRetriever(catalog=catalog, kb_chunks=kb_chunks, lugares_store=lugares_store)
    backend_label = "chroma_cosine + hybrid" if lugares_store is not None else "offline_bm25 + hybrid"

    cases = evaluate_cases(naive, hybrid)
    naive_hits = sum(1 for c in cases if c.naive_passed)
    hybrid_hits = sum(1 for c in cases if c.hybrid_passed)

    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# Experimento 03 — Fallos de búsqueda semántica y mitigación híbrida (Clase 4)",
        "",
        f"_Generado automáticamente el {generated_at} — backend evaluado: **`{backend_label}`**._",
        "",
        "## 1. Matriz comparativa (baseline ingenuo vs. `HybridRetriever`)",
        "",
        "| ID | Consulta | Tipo de fallo | Baseline ingenuo (substring / BM25 puro) | `HybridRetriever` (alias + fuzzy + desambiguación + negación) | Estado |",
        "|---|---|---|---|---|---|",
    ]
    for c in cases:
        status = "Mitigado" if c.hybrid_passed else "Fallido"
        lines.append(
            f"| `{c.case_id}` | `{c.query}` | {c.failure_type} | {c.naive_summary} | "
            f"{c.hybrid_summary} | **{status}** |"
        )

    lines.extend(
        [
            "",
            "## 2. Resumen cuantitativo",
            "",
            f"- **Baseline ingenuo:** **{naive_hits}/{len(cases)}** casos resueltos correctamente "
            f"(`{(naive_hits / len(cases)) * 100:.1f}%`).",
            f"- **`HybridRetriever`:** **{hybrid_hits}/{len(cases)}** casos resueltos correctamente "
            f"(`{(hybrid_hits / len(cases)) * 100:.1f}%`).",
            "",
            "## 3. Mecanismos de mitigación aplicados (`backend/src/ruta_patrimonial/`)",
            "",
            "1. **Diccionario versionado de alias quiteños (`ingestion/overrides.py`)**: mapea nombres "
            "populares (*Museo de Cera*, *La Compañía*, *MET*, *El Alabado*) sin modificar las fichas originales.",
            "2. **Coincidencia difusa (`rapidfuzz` `ratio` ≥ 0,82 y `token_set_ratio` ≥ 0,90)**: absorbe "
            "errores tipográficos tanto del usuario como del propio Geoportal (`Yaku Parque Mueso del Agua`).",
            "3. **Desambiguación explícita (`AMBIGUOUS_GROUPS` + delta coseno `≤ 0,04`)**: detiene la "
            "elección arbitraria en homónimos (*San Francisco*, *Santo Domingo*, *Santa Clara*, *San Agustín*, *El Carmen*).",
            "4. **Registro de entidades sin ficha (`UNLISTED_PLACE_NOTES`)**: evita inventar coordenadas "
            "para *Carondelet*, *La Ronda* y *Plaza de San Francisco*.",
            "5. **Filtrado estructurado de negaciones (`excluded_categories`)**: extrae categorías rechazadas "
            "(*«sin teatros»*) en un parámetro booleano exacto, dado que la similitud léxica/vectorial atrae "
            "precisamente los términos negados.",
            "",
        ]
    )

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text("\n".join(lines), encoding="utf-8")

    print(
        f"[03_semantic_failures] OK -> {RESULTS_PATH}\n"
        f"  backend={backend_label} | naive={naive_hits}/{len(cases)} | hybrid={hybrid_hits}/{len(cases)}"
    )
    return 0 if hybrid_hits == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
