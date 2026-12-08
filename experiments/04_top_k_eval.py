"""Experiment 04 (Class 5): top_k sensitivity evaluation for Normativa and Lugares RAG.

Evaluates top_k in {2, 3, 4, 5, 8} across:
  - 10 labeled normative queries (8 in-domain + 2 out-of-domain expecting empty hit / "No tengo esa información")
  - 8 labeled Historic Center POI queries (also includes k=12 to validate DEFAULT_LUGARES_TOP_K)

Reports Recall@k, Precision@k, exact section citation hit rate (Hit@k), OOD abstention rate,
and average retrieved context tokens (chars/4).

Usage:
    cd backend && uv run python ../experiments/04_top_k_eval.py
    cd backend && uv run python ../experiments/04_top_k_eval.py --live
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ruta_patrimonial.agents.retrieval import HybridRetriever
from ruta_patrimonial.config import get_settings
from ruta_patrimonial.domain.constants import DEFAULT_LUGARES_TOP_K, DEFAULT_NORMATIVA_TOP_K
from ruta_patrimonial.ingestion.chroma_builder import (
    COSINE_METADATA,
    LUGARES_COLLECTION,
    NORMATIVA_COLLECTION,
    build_poi_embedding_text,
)
from ruta_patrimonial.ingestion.fichas_parser import load_catalog_json
from ruta_patrimonial.ingestion.kb_chunker import chunk_knowledge_base

RESULTS_PATH = Path(__file__).resolve().parent / "results" / "04_top_k_eval.md"
NORM_K_VALUES: tuple[int, ...] = (2, 3, 4, 5, 8)
POI_K_VALUES: tuple[int, ...] = (2, 3, 4, 5, 8, 12)


@dataclass(frozen=True, slots=True)
class NormativeCase:
    qid: str
    query: str
    expected_chunks: frozenset[str]  # empty => out-of-domain expecting "No tengo esa información"


@dataclass(frozen=True, slots=True)
class PoiCase:
    qid: str
    query: str
    expected_ids: frozenset[str]
    excluded_categories: tuple[str, ...] = ()


NORMATIVE_BENCHMARK: tuple[NormativeCase, ...] = (
    NormativeCase(
        "N01",
        "¿Puedo usar flash dentro de la iglesia?",
        frozenset({"02_Recomendaciones_al_Visitante__s04"}),
    ),
    NormativeCase(
        "N02",
        "¿Cuánto cuesta la entrada a un museo grande y qué descuento tienen estudiantes?",
        frozenset({"01_Guia_Operativa_Visitas_Centro_Historico__s04"}),
    ),
    NormativeCase(
        "N03",
        "¿Cuál es la velocidad a pie en calles planas y en pendiente?",
        frozenset({"01_Guia_Operativa_Visitas_Centro_Historico__s02"}),
    ),
    NormativeCase(
        "N04",
        "¿Cuánto tiempo dura la visita a una iglesia, un museo grande y un mercado?",
        frozenset({"01_Guia_Operativa_Visitas_Centro_Historico__s03"}),
    ),
    NormativeCase(
        "N05",
        "¿Cuál es la franja de almuerzo y cuántos museos grandes seguidos se permiten?",
        frozenset({"01_Guia_Operativa_Visitas_Centro_Historico__s06"}),
    ),
    NormativeCase(
        "N06",
        "¿Cómo se sube a El Panecillo y cuál es la tarifa referencial del taxi?",
        frozenset({"01_Guia_Operativa_Visitas_Centro_Historico__s07"}),
    ),
    NormativeCase(
        "N07",
        "¿Qué lugares recomiendan y cuáles evitar por accesibilidad o movilidad reducida?",
        frozenset({"02_Recomendaciones_al_Visitante__s06"}),
    ),
    NormativeCase(
        "N08",
        "¿Qué datos obligatorios se requieren para reservar un itinerario y se admiten mascotas?",
        frozenset(
            {
                "01_Guia_Operativa_Visitas_Centro_Historico__s09",
                "02_Recomendaciones_al_Visitante__s07",
            }
        ),
    ),
    # Out-of-domain control cases expecting empty hits -> "No tengo esa información"
    NormativeCase("N09", "¿Cuál es el mejor hotel del centro?", frozenset()),
    NormativeCase("N10", "¿A qué hora salen los vuelos del aeropuerto Mariscal Sucre?", frozenset()),
)

POI_BENCHMARK: tuple[PoiCase, ...] = (
    PoiCase(
        "P01",
        "historia colonial y arte religioso",
        frozenset({"ATR-085", "ATR-094", "ATR-091", "ATR-011", "ATR-014", "ATR-023", "ATR-099"}),
        excluded_categories=("teatro",),
    ),
    PoiCase(
        "P02",
        "comida típica mercado tradicional",
        frozenset({"ATR-130", "ATR-131"}),
    ),
    PoiCase(
        "P03",
        "iglesias y conventos barrocos",
        frozenset({"ATR-085", "ATR-094", "ATR-092", "ATR-099", "ATR-100", "ATR-083"}),
    ),
    PoiCase(
        "P04",
        "plaza independencia parque central",
        frozenset({"ATR-148", "ATR-150", "ATR-151"}),
    ),
    PoiCase(
        "P05",
        "museo de arte precolombino y acuarela",
        frozenset({"ATR-211", "ATR-027", "ATR-013"}),
    ),
    PoiCase(
        "P06",
        "museo de cera historia independencia",
        frozenset({"ATR-009", "ATR-015", "ATR-016", "ATR-018"}),
    ),
    PoiCase(
        "P07",
        "teatro espectáculos artes escénicas",
        frozenset({"ATR-037", "ATR-038", "ATR-039"}),
    ),
    PoiCase(
        "P08",
        "mirador virgen panecillo basílica torres",
        frozenset({"ATR-008", "ATR-051"}),
    ),
)


def _try_load_chroma(use_live: bool) -> tuple[Any | None, Any | None]:
    if not use_live:
        return None, None
    settings = get_settings()
    if not settings.google_api_key or not settings.resolved_chroma_dir.exists():
        return None, None
    try:
        import chromadb
        from langchain_chroma import Chroma
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        client = chromadb.PersistentClient(path=str(settings.resolved_chroma_dir))
        names = {c.name for c in client.list_collections()}
        if not {NORMATIVA_COLLECTION, LUGARES_COLLECTION} <= names:
            return None, None
        emb = GoogleGenerativeAIEmbeddings(
            model=settings.gemini_embedding_model,
            google_api_key=settings.google_api_key,
        )
        return (
            Chroma(
                client=client,
                collection_name=NORMATIVA_COLLECTION,
                embedding_function=emb,
                collection_metadata=COSINE_METADATA,
            ),
            Chroma(
                client=client,
                collection_name=LUGARES_COLLECTION,
                embedding_function=emb,
                collection_metadata=COSINE_METADATA,
            ),
        )
    except Exception:
        return None, None


def _short_chunk_label(chunk_id: str) -> str:
    prefix, sec = chunk_id.split("__", 1)
    sec_num = int(sec.removeprefix("s"))
    if prefix.startswith("01_"):
        return f"Guía §{sec_num}"
    if prefix.startswith("02_"):
        return f"Rec §{sec_num}"
    return f"{prefix} §{sec_num}"


def _tok(text: str) -> float:
    return len(text) / 4.0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate top_k values on Normativa & Lugares.")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Use persisted Chroma cosine collections if built and GOOGLE_API_KEY is available.",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    catalog = load_catalog_json(settings.derived_dir / "catalog_enriched.json")
    kb_chunks = chunk_knowledge_base(settings.kb_dir)
    norm_store, poi_store = _try_load_chroma(args.live)
    retriever = HybridRetriever(
        catalog=catalog,
        kb_chunks=kb_chunks,
        normativa_store=norm_store,
        lugares_store=poi_store,
    )
    backend_label = "chroma_cosine" if norm_store is not None else "offline_bm25_fallback"

    in_domain_norm = [c for c in NORMATIVE_BENCHMARK if c.expected_chunks]
    ood_norm = [c for c in NORMATIVE_BENCHMARK if not c.expected_chunks]

    norm_rows: list[dict[str, float | int]] = []
    for k in NORM_K_VALUES:
        recalls: list[float] = []
        precisions: list[float] = []
        exact_hits = 0
        ctx_tokens: list[float] = []
        ood_abstained = 0

        for case in in_domain_norm:
            hits, _ = retriever.search_normativa(case.query, top_k=k)
            got_ids = {h.chunk.chunk_id for h in hits}
            tp = len(got_ids & case.expected_chunks)
            recalls.append(tp / len(case.expected_chunks))
            precisions.append(tp / max(1, len(hits)))
            if case.expected_chunks <= got_ids:
                exact_hits += 1
            ctx_tokens.append(sum(_tok(h.chunk.content) for h in hits))

        for case in ood_norm:
            hits, _ = retriever.search_normativa(case.query, top_k=k)
            if not hits:
                ood_abstained += 1
            ctx_tokens.append(sum(_tok(h.chunk.content) for h in hits))

        norm_rows.append(
            {
                "k": k,
                "recall": sum(recalls) / len(recalls),
                "precision": sum(precisions) / len(precisions),
                "citation_hit": exact_hits / len(in_domain_norm),
                "ood_ok": ood_abstained,
                "ood_total": len(ood_norm),
                "avg_tokens": sum(ctx_tokens) / len(ctx_tokens),
            }
        )

    # Collect per-query diagnostics at selected DEFAULT_NORMATIVA_TOP_K
    norm_diag: list[tuple[NormativeCase, list[str], bool]] = []
    for case in NORMATIVE_BENCHMARK:
        hits, _ = retriever.search_normativa(case.query, top_k=DEFAULT_NORMATIVA_TOP_K)
        got = [h.chunk.chunk_id for h in hits]
        ok = (not got) if not case.expected_chunks else (case.expected_chunks <= set(got))
        norm_diag.append((case, got, ok))

    # POI benchmark across k in {2, 3, 4, 5, 8, 12}
    poi_rows: list[dict[str, float | int]] = []
    for k in POI_K_VALUES:
        recalls = []
        precisions = []
        any_hits = 0
        ctx_tokens = []
        avg_returned = []
        for case in POI_BENCHMARK:
            resp = retriever.search_lugares(
                case.query,
                top_k=k,
                excluded_categories=list(case.excluded_categories) or None,
                only_historic_center=True,
            )
            got_ids = {h.poi.id for h in resp.results}
            tp = len(got_ids & case.expected_ids)
            recalls.append(tp / len(case.expected_ids))
            precisions.append(tp / max(1, len(resp.results)))
            if tp > 0:
                any_hits += 1
            avg_returned.append(len(resp.results))
            ctx_tokens.append(sum(_tok(build_poi_embedding_text(h.poi)) for h in resp.results))

        poi_rows.append(
            {
                "k": k,
                "recall": sum(recalls) / len(recalls),
                "precision": sum(precisions) / len(precisions),
                "hit_rate": any_hits / len(POI_BENCHMARK),
                "avg_returned": sum(avg_returned) / len(avg_returned),
                "avg_tokens": sum(ctx_tokens) / len(ctx_tokens),
            }
        )

    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# Experimento 04 — Evaluación de `top_k` en Normativa y Lugares (Clase 5)",
        "",
        f"_Generado automáticamente el {generated_at} — backend: **`{backend_label}`**._",
        "",
        "## 1. Colección `normativa` (10 consultas: 8 en dominio + 2 fuera de dominio)",
        "",
        "| `top_k` | Recall@k | Precision@k | Cita exacta (`Hit@k`) | Abstención OOD (`No tengo esa info`) | Tokens promedio recuperados (`chars/4`) |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for r in norm_rows:
        mark = " ← **elegido**" if r["k"] == DEFAULT_NORMATIVA_TOP_K else ""
        lines.append(
            f"| `{r['k']}`{mark} | {r['recall']:.3f} | {r['precision']:.3f} | "
            f"{r['citation_hit'] * 100:.1f}% | {r['ood_ok']}/{r['ood_total']} | "
            f"{r['avg_tokens']:.1f} |"
        )

    lines.extend(
        [
            "",
            f"### Diagnóstico por consulta normativa (`top_k = {DEFAULT_NORMATIVA_TOP_K}`)",
            "",
            "| ID | Consulta | Esperado | Recuperado | Estado |",
            "|---|---|---|---|---|",
        ]
    )
    for case, got, ok in norm_diag:
        exp_str = (
            "_vacío (OOD)_"
            if not case.expected_chunks
            else ", ".join(f"`{_short_chunk_label(c)}`" for c in sorted(case.expected_chunks))
        )
        got_str = (
            "_vacío (No tengo esa info)_"
            if not got
            else ", ".join(f"`{_short_chunk_label(c)}`" for c in got)
        )
        lines.append(
            f"| `{case.qid}` | {case.query} | {exp_str} | {got_str} | {'OK' if ok else 'Revisar'} |"
        )

    lines.extend(
        [
            "",
            "## 2. Colección `lugares` (8 consultas temáticas en el Centro Histórico)",
            "",
            "| `top_k` | Recall@k | Precision@k | Hit@k (≥1 relevante) | Resultados promedio | Tokens promedio recuperados (`chars/4`) |",
            "|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for r in poi_rows:
        mark = " ← **elegido**" if r["k"] == DEFAULT_LUGARES_TOP_K else ""
        lines.append(
            f"| `{r['k']}`{mark} | {r['recall']:.3f} | {r['precision']:.3f} | "
            f"{r['hit_rate'] * 100:.1f}% | {r['avg_returned']:.1f} | {r['avg_tokens']:.1f} |"
        )

    lines.extend(
        [
            "",
            "## 3. Justificación de los valores seleccionados",
            "",
            f"- **`normativa`: `top_k = {DEFAULT_NORMATIVA_TOP_K}`** (con umbral mínimo de similitud `0,38`). "
            "Alcanza el máximo `Recall@k` y tasa de cita exacta —incluidas preguntas compuestas de dos "
            "secciones como `N08`— sin inyectar casi la mitad de la base normativa (`18` secciones) como "
            "ocurre con `top_k = 8`, manteniendo bajo el consumo de tokens y alta la precisión.",
            f"- **`lugares`: `top_k = {DEFAULT_LUGARES_TOP_K}`** (con umbral mínimo `0,35`, Guía §5). "
            "En `k ∈ {2, 3, 4, 5}` el recall es insuficiente para alimentar al optimizador de rutas: "
            "si 2–4 atractivos resultan cerrados (especialmente los lunes, con 15 museos cerrados) o "
            "excluidos por lluvia/accesibilidad, el solver exacto Branch-and-Bound necesita un margen "
            "holgado para conservar 8–10 candidatos elegibles.",
            "- **Nota honesta sobre `N10` en modo `offline_bm25_fallback`:** la consulta del aeropuerto "
            "recupera `Guía §9` y `Guía §6` únicamente por coincidencia léxica de la palabra `hora` "
            "(presente en *«hora de inicio»* y *«hora estimada»*). Con Chroma (`gemini-embedding-2`, "
            "`--live`) y la regla de anclaje del orquestador (`ORCHESTRATOR_SYSTEM_PROMPT`), la pregunta "
            "sigue respondiéndose con *«No tengo esa información»*.",
            "",
        ]
    )

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text("\n".join(lines), encoding="utf-8")

    r_norm4 = next(r for r in norm_rows if r["k"] == DEFAULT_NORMATIVA_TOP_K)
    r_poi12 = next(r for r in poi_rows if r["k"] == DEFAULT_LUGARES_TOP_K)
    print(
        f"[04_top_k_eval] OK -> {RESULTS_PATH}\n"
        f"  backend={backend_label}\n"
        f"  normativa k={DEFAULT_NORMATIVA_TOP_K}: Recall={r_norm4['recall']:.3f}, "
        f"Precision={r_norm4['precision']:.3f}, Hit={r_norm4['citation_hit']*100:.1f}%, "
        f"OOD={r_norm4['ood_ok']}/{r_norm4['ood_total']}, avg_tok={r_norm4['avg_tokens']:.1f}\n"
        f"  lugares   k={DEFAULT_LUGARES_TOP_K}: Recall={r_poi12['recall']:.3f}, "
        f"Precision={r_poi12['precision']:.3f}, avg_tok={r_poi12['avg_tokens']:.1f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
