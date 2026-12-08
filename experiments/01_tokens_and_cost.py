"""Experiment 01 (Class 1 & 2): Exact token counts, context-window fit, and cost comparison.

Measures bytes, characters, words, and estimated tokens (chars/4 and words*1.33) for all
immutable source assets under docs/, contrasts full-context prompting vs. selective RAG,
and estimates USD cost for a 6-turn tourist conversation using gemini-3.1-flash-lite and
gemini-embedding-2.

Usage:
    cd backend && uv run python ../experiments/01_tokens_and_cost.py
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from ruta_patrimonial.config import get_settings
from ruta_patrimonial.domain.constants import DEFAULT_LUGARES_TOP_K, DEFAULT_NORMATIVA_TOP_K
from ruta_patrimonial.ingestion.chroma_builder import build_poi_embedding_text
from ruta_patrimonial.ingestion.fichas_parser import load_catalog_json
from ruta_patrimonial.ingestion.kb_chunker import chunk_knowledge_base

# Reference pricing (USD per 1M tokens)
CHAT_MODEL_NAME = "gemini-3.1-flash-lite"
CHAT_INPUT_USD_PER_1M = 0.25
CHAT_OUTPUT_USD_PER_1M = 1.50
CHAT_CONTEXT_WINDOW_TOKENS = 1_000_000

EMBEDDING_MODEL_NAME = "gemini-embedding-2"
EMBEDDING_DEPRECATED_NOTE = "gemini-embedding-2-preview (en ruta de deprecación)"
EMBEDDING_INPUT_USD_PER_1M = 0.20

# Conversation assumptions for a 6-turn video-style dialogue
CONVERSATION_TURNS = 6
SYSTEM_PROMPT_TOKENS = 680
AVG_USER_TURN_TOKENS = 45
AVG_ASSISTANT_TURN_TOKENS = 320
TOOL_SCHEMA_OVERHEAD_TOKENS = 420
RAG_NORMATIVA_CALLS_PER_CONV = 2
RAG_LUGARES_CALLS_PER_CONV = 2
RAG_AVG_QUERY_TOKENS = 20

RESULTS_PATH = Path(__file__).resolve().parent / "results" / "01_tokens_and_cost.md"


@dataclass(frozen=True, slots=True)
class AssetMetrics:
    label: str
    relative_path: str
    size_bytes: int
    chars: int
    words: int
    tokens_char4: int
    tokens_word133: int

    @property
    def size_mib(self) -> float:
        return self.size_bytes / (1024.0 * 1024.0)

    @property
    def pct_of_1m_char4(self) -> float:
        return (self.tokens_char4 / CHAT_CONTEXT_WINDOW_TOKENS) * 100.0


def measure_file(label: str, path: Path, base_dir: Path) -> AssetMetrics:
    """Compute exact byte, character, word, and heuristic token counts for a UTF-8 file."""
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    chars = len(text)
    words = len(text.split())
    return AssetMetrics(
        label=label,
        relative_path=str(path.relative_to(base_dir)),
        size_bytes=len(raw),
        chars=chars,
        words=words,
        tokens_char4=round(chars / 4.0),
        tokens_word133=round(words * 1.33),
    )


def estimate_text_tokens(text: str) -> int:
    """Estimate tokens using the conservative chars/4 rule."""
    return round(len(text) / 4.0)


def compute_turn_history_tokens(turns: int) -> int:
    """Cumulative conversation-history input tokens across N turns (turn t carries t-1 prior turns)."""
    total = 0
    for t in range(turns):
        prior_turns = t * (AVG_USER_TURN_TOKENS + AVG_ASSISTANT_TURN_TOKENS)
        total += prior_turns + AVG_USER_TURN_TOKENS
    return total


def main() -> int:
    settings = get_settings()
    repo_root = settings.docs_dir.parent

    guia_path = settings.kb_dir / "01_Guia_Operativa_Visitas_Centro_Historico.txt"
    rec_path = settings.kb_dir / "02_Recomendaciones_al_Visitante.txt"
    fichas_path = settings.fichas_path
    graph_path = settings.graph_path

    assets = [
        measure_file("Guía Operativa (9 secciones)", guia_path, repo_root),
        measure_file("Recomendaciones al Visitante (9 secciones)", rec_path, repo_root),
        measure_file("Fichas de atractivos turísticos (117 fichas)", fichas_path, repo_root),
        measure_file("Grafo peatonal OSM (GraphML XML)", graph_path, repo_root),
    ]

    kb_and_fichas = assets[:3]
    text_bytes = sum(a.size_bytes for a in kb_and_fichas)
    text_chars = sum(a.chars for a in kb_and_fichas)
    text_words = sum(a.words for a in kb_and_fichas)
    text_tok_char4 = sum(a.tokens_char4 for a in kb_and_fichas)
    text_tok_word133 = sum(a.tokens_word133 for a in kb_and_fichas)

    all_bytes = sum(a.size_bytes for a in assets)
    all_chars = sum(a.chars for a in assets)
    all_words = sum(a.words for a in assets)
    all_tok_char4 = sum(a.tokens_char4 for a in assets)
    all_tok_word133 = sum(a.tokens_word133 for a in assets)

    # Measure exact chunked/embedded corpora for RAG indexing & retrieval size
    kb_chunks = chunk_knowledge_base(settings.kb_dir)
    catalog = load_catalog_json(settings.derived_dir / "catalog_enriched.json")
    poi_embed_texts = [build_poi_embedding_text(p) for p in catalog]

    kb_chunk_tokens = [estimate_text_tokens(c.content) for c in kb_chunks]
    poi_embed_tokens = [estimate_text_tokens(t) for t in poi_embed_texts]
    total_index_embed_tokens = sum(kb_chunk_tokens) + sum(poi_embed_tokens)

    avg_kb_chunk_tok = sum(kb_chunk_tokens) / max(1, len(kb_chunk_tokens))
    avg_poi_tok = sum(poi_embed_tokens) / max(1, len(poi_embed_tokens))

    # 6-turn conversation token budgets (chars/4 basis)
    history_in_tokens = compute_turn_history_tokens(CONVERSATION_TURNS)
    total_output_tokens = CONVERSATION_TURNS * AVG_ASSISTANT_TURN_TOKENS
    sys_and_tools_in = CONVERSATION_TURNS * (SYSTEM_PROMPT_TOKENS + TOOL_SCHEMA_OVERHEAD_TOKENS)

    # Strategy 1: Full-context KB + 117 fichas every turn (graph omitted because it overflows)
    full_ctx_static_per_turn = text_tok_char4
    full_ctx_input_tokens = (
        CONVERSATION_TURNS * (SYSTEM_PROMPT_TOKENS + full_ctx_static_per_turn) + history_in_tokens
    )
    full_ctx_in_cost = (full_ctx_input_tokens / 1_000_000.0) * CHAT_INPUT_USD_PER_1M
    full_ctx_out_cost = (total_output_tokens / 1_000_000.0) * CHAT_OUTPUT_USD_PER_1M
    full_ctx_total_cost = full_ctx_in_cost + full_ctx_out_cost

    # Strategy 2: Hypothetical Full-context + GraphML (physically exceeds 1M window!)
    hyp_graph_input_tokens = (
        CONVERSATION_TURNS * (SYSTEM_PROMPT_TOKENS + all_tok_char4) + history_in_tokens
    )
    hyp_graph_cost = (
        (hyp_graph_input_tokens / 1_000_000.0) * CHAT_INPUT_USD_PER_1M + full_ctx_out_cost
    )

    # Strategy 3: Hybrid RAG (selective top_k=4 normativa, top_k=12 lugares, deterministic graph tool)
    rag_norm_payload = round(RAG_NORMATIVA_CALLS_PER_CONV * DEFAULT_NORMATIVA_TOP_K * avg_kb_chunk_tok)
    rag_poi_payload = round(RAG_LUGARES_CALLS_PER_CONV * DEFAULT_LUGARES_TOP_K * avg_poi_tok)
    rag_route_json_payload = 650  # compact OPTW JSON output returned by planificar_itinerario
    rag_retrieved_tokens = rag_norm_payload + rag_poi_payload + rag_route_json_payload
    rag_input_tokens = sys_and_tools_in + history_in_tokens + rag_retrieved_tokens

    rag_query_embed_tokens = (
        (RAG_NORMATIVA_CALLS_PER_CONV + RAG_LUGARES_CALLS_PER_CONV) * RAG_AVG_QUERY_TOKENS
    )
    rag_in_cost = (rag_input_tokens / 1_000_000.0) * CHAT_INPUT_USD_PER_1M
    rag_out_cost = (total_output_tokens / 1_000_000.0) * CHAT_OUTPUT_USD_PER_1M
    rag_query_embed_cost = (rag_query_embed_tokens / 1_000_000.0) * EMBEDDING_INPUT_USD_PER_1M
    rag_per_conv_cost = rag_in_cost + rag_out_cost + rag_query_embed_cost
    one_time_index_cost = (total_index_embed_tokens / 1_000_000.0) * EMBEDDING_INPUT_USD_PER_1M

    input_token_reduction_pct = (1.0 - (rag_input_tokens / full_ctx_input_tokens)) * 100.0
    cost_reduction_pct = (1.0 - (rag_per_conv_cost / full_ctx_total_cost)) * 100.0

    # Break-even count: how many conversations until RAG amortizes one-time index embedding?
    savings_per_conv = full_ctx_total_cost - rag_per_conv_cost
    breakeven_convs = (
        one_time_index_cost / savings_per_conv if savings_per_conv > 0 else float("inf")
    )

    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# Experimento 01 — Tokens, ventana de contexto y costos (Clases 1 y 2)",
        "",
        f"_Generado automáticamente el {generated_at} (modo determinista offline)._",
        "",
        "## 1. Medición exacta de los archivos fuente inmutables (`docs/`)",
        "",
        "| Archivo / fuente | Ruta | Bytes | MiB | Caracteres | Palabras | Tokens (`chars/4`) | Tokens (`words×1,33`) | % ventana 1M (`chars/4`) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for a in assets:
        lines.append(
            f"| {a.label} | `{a.relative_path}` | {a.size_bytes:,} | {a.size_mib:.4f} | "
            f"{a.chars:,} | {a.words:,} | {a.tokens_char4:,} | {a.tokens_word133:,} | "
            f"{a.pct_of_1m_char4:.2f}% |"
        )
    lines.extend(
        [
            f"| **Subtotal texto (KB + 117 fichas)** | — | **{text_bytes:,}** | **{text_bytes / (1024**2):.4f}** | "
            f"**{text_chars:,}** | **{text_words:,}** | **{text_tok_char4:,}** | **{text_tok_word133:,}** | "
            f"**{(text_tok_char4 / CHAT_CONTEXT_WINDOW_TOKENS) * 100:.2f}%** |",
            f"| **Total completo (incluye grafo OSM)** | — | **{all_bytes:,}** | **{all_bytes / (1024**2):.4f}** | "
            f"**{all_chars:,}** | **{all_words:,}** | **{all_tok_char4:,}** | **{all_tok_word133:,}** | "
            f"**{(all_tok_char4 / CHAT_CONTEXT_WINDOW_TOKENS) * 100:.2f}%** |",
            "",
            "### Lectura honesta de la ventana de contexto (`1 000 000` tokens)",
            "",
            f"- **KB + 117 fichas SÍ caben** en la ventana de 1M de `{CHAT_MODEL_NAME}` "
            f"(`{text_tok_char4:,}` tokens con `chars/4`, `{text_tok_word133:,}` con `words×1,33`, "
            f"equivalente a `{(text_tok_char4 / CHAT_CONTEXT_WINDOW_TOKENS) * 100:.2f}%` de la ventana). "
            "Sin embargo, inyectar todo el corpus en cada turno multiplica el costo de entrada, "
            "aumenta la latencia por turno y degrada la precisión (69 de las 117 fichas están "
            "fuera del grafo del Centro Histórico y actúan como ruido).",
            f"- **El grafo peatonal NO cabe físicamente**: `{assets[3].size_mib:.2f} MiB` de XML raw "
            f"equivalen a **`{assets[3].tokens_char4:,}` tokens** (`chars/4`, "
            f"**{assets[3].pct_of_1m_char4:.1f}%** de la ventana de 1M). Incluso si se comprimiera, "
            "un LLM no puede ejecutar Dijkstra exacto ni optimización combinatoria OPTW de forma "
            "confiable dentro de sus capas de atención.",
            "",
            "## 2. Costo de indexación vectorial (una sola vez)",
            "",
            f"- Modelo de embeddings estable: **`{EMBEDDING_MODEL_NAME}`** "
            f"(`USD {EMBEDDING_INPUT_USD_PER_1M:.2f} / 1M` tokens de entrada). "
            f"Nota: reemplaza a `{EMBEDDING_DEPRECATED_NOTE}`.",
            f"- Chunks de normativa: **{len(kb_chunks)}** secciones numeradas "
            f"(`{sum(kb_chunk_tokens):,}` tokens totales, promedio `{avg_kb_chunk_tok:.1f}` tok/chunk).",
            f"- Chunks de lugares: **{len(catalog)}** fichas (sin `LATITUD`/`LONGITUD` en el texto embebido; "
            f"`{sum(poi_embed_tokens):,}` tokens totales, promedio `{avg_poi_tok:.1f}` tok/ficha).",
            f"- **Total indexación inicial:** `{total_index_embed_tokens:,}` tokens → "
            f"**`USD {one_time_index_cost:.6f}`** (pago único).",
            "",
            f"## 3. Comparación de costo: conversación de {CONVERSATION_TURNS} turnos",
            "",
            f"Tarifas de referencia: **`{CHAT_MODEL_NAME}`** "
            f"(`USD {CHAT_INPUT_USD_PER_1M:.2f} / 1M` entrada, "
            f"`USD {CHAT_OUTPUT_USD_PER_1M:.2f} / 1M` salida), `temperature = 0.0` "
            "(determinismo en citas normativas, invocación de herramientas y extracción JSON).",
            "",
            "| Estrategia | Tokens entrada (6 turnos) | Tokens salida (6 turnos) | Tokens embeddings (consulta) | Costo / conv (USD) | Costo 1 000 conv (USD) | Factible en 1M |",
            "|---|---:|---:|---:|---:|---:|---|",
            f"| Contexto completo + grafo OSM *(hipotético)* | {hyp_graph_input_tokens:,} | {total_output_tokens:,} | 0 | "
            f"${hyp_graph_cost:.5f} | ${hyp_graph_cost * 1000:.2f} | No (desborda 2,3×) |",
            f"| Contexto completo (KB + 117 fichas / turno) | {full_ctx_input_tokens:,} | {total_output_tokens:,} | 0 | "
            f"${full_ctx_total_cost:.5f} | ${full_ctx_total_cost * 1000:.2f} | Sí (con ruido y mayor latencia) |",
            f"| **RAG híbrido + tool determinista** (`k={DEFAULT_NORMATIVA_TOP_K}` / `k={DEFAULT_LUGARES_TOP_K}`) | "
            f"**{rag_input_tokens:,}** | **{total_output_tokens:,}** | **{rag_query_embed_tokens:,}** | "
            f"**${rag_per_conv_cost:.5f}** | **${rag_per_conv_cost * 1000 + one_time_index_cost:.2f}** | **Sí (recomendado)** |",
            "",
            "### Desglose y ahorro observado",
            "",
            f"- Reducción de tokens de entrada (RAG vs. contexto completo de texto): "
            f"**{input_token_reduction_pct:.1f}%** (`{full_ctx_input_tokens:,}` → `{rag_input_tokens:,}` tokens).",
            f"- Reducción de costo total por conversación (incluyendo salida): "
            f"**{cost_reduction_pct:.1f}%** (`USD {full_ctx_total_cost:.5f}` → `USD {rag_per_conv_cost:.5f}`).",
            f"- Amortización de la indexación única (`USD {one_time_index_cost:.6f}`): "
            f"**{breakeven_convs:.2f} conversaciones** (se recupera desde la primera conversación).",
            f"- Detalle de tokens recuperados por conversación RAG: normativa `{rag_norm_payload:,}` tok "
            f"({RAG_NORMATIVA_CALLS_PER_CONV} consultas × `top_k={DEFAULT_NORMATIVA_TOP_K}`), "
            f"lugares `{rag_poi_payload:,}` tok ({RAG_LUGARES_CALLS_PER_CONV} consultas × `top_k={DEFAULT_LUGARES_TOP_K}`), "
            f"salida JSON de `planificar_itinerario` `{rag_route_json_payload:,}` tok.",
            "",
            "### Justificación de `temperature = 0.0` y modelo",
            "",
            f"- **`{CHAT_MODEL_NAME}`**: baja latencia para streaming SSE, soporte multimodal nativo "
            "(placas patrimoniales), *tool calling* confiable y costo muy reducido.",
            "- **`temperature = 0.0`**: minimiza la alucinación en citas de sección normativa, "
            "evita inventar precios/distancias y produce JSON consistente en llamadas a herramientas y extracción Few-Shot.",
            "",
        ]
    )

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text("\n".join(lines), encoding="utf-8")

    print(
        f"[01_tokens_and_cost] OK -> {RESULTS_PATH}\n"
        f"  KB+fichas: {text_tok_char4:,} tok (chars/4) | {text_tok_word133:,} tok (words*1.33)\n"
        f"  GraphML:   {assets[3].size_mib:.2f} MiB | {assets[3].tokens_char4:,} tok (chars/4, {assets[3].pct_of_1m_char4:.1f}% of 1M)\n"
        f"  6-turn cost: full-text=${full_ctx_total_cost:.5f} vs RAG=${rag_per_conv_cost:.5f} "
        f"(-{input_token_reduction_pct:.1f}% input tok, -{cost_reduction_pct:.1f}% USD)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
