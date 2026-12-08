# Experimento 01 — Tokens, ventana de contexto y costos (Clases 1 y 2)

_Generado automáticamente el 2026-12-08 03:53 UTC (modo determinista offline)._

## 1. Medición exacta de los archivos fuente inmutables (`docs/`)

| Archivo / fuente | Ruta | Bytes | MiB | Caracteres | Palabras | Tokens (`chars/4`) | Tokens (`words×1,33`) | % ventana 1M (`chars/4`) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Guía Operativa (9 secciones) | `docs/base_conocimiento/01_Guia_Operativa_Visitas_Centro_Historico.txt` | 3,228 | 0.0031 | 3,187 | 532 | 797 | 708 | 0.08% |
| Recomendaciones al Visitante (9 secciones) | `docs/base_conocimiento/02_Recomendaciones_al_Visitante.txt` | 1,894 | 0.0018 | 1,872 | 302 | 468 | 402 | 0.05% |
| Fichas de atractivos turísticos (117 fichas) | `docs/datos_mapa/fichas_atractivos_turisticos.txt` | 57,366 | 0.0547 | 56,338 | 7,942 | 14,084 | 10,563 | 1.41% |
| Grafo peatonal OSM (GraphML XML) | `docs/datos_mapa/grafo_centro_historico_walk.graphml` | 9,137,212 | 8.7139 | 9,135,100 | 625,442 | 2,283,775 | 831,838 | 228.38% |
| **Subtotal texto (KB + 117 fichas)** | — | **62,488** | **0.0596** | **61,397** | **8,776** | **15,349** | **11,673** | **1.53%** |
| **Total completo (incluye grafo OSM)** | — | **9,199,700** | **8.7735** | **9,196,497** | **634,218** | **2,299,124** | **843,511** | **229.91%** |

### Lectura honesta de la ventana de contexto (`1 000 000` tokens)

- **KB + 117 fichas SÍ caben** en la ventana de 1M de `gemini-3.1-flash-lite` (`15,349` tokens con `chars/4`, `11,673` con `words×1,33`, equivalente a `1.53%` de la ventana). Sin embargo, inyectar todo el corpus en cada turno multiplica el costo de entrada, aumenta la latencia por turno y degrada la precisión (69 de las 117 fichas están fuera del grafo del Centro Histórico y actúan como ruido).
- **El grafo peatonal NO cabe físicamente**: `8.71 MiB` de XML raw equivalen a **`2,283,775` tokens** (`chars/4`, **228.4%** de la ventana de 1M). Incluso si se comprimiera, un LLM no puede ejecutar Dijkstra exacto ni optimización combinatoria OPTW de forma confiable dentro de sus capas de atención.

## 2. Costo de indexación vectorial (una sola vez)

- Modelo de embeddings estable: **`gemini-embedding-2`** (`USD 0.20 / 1M` tokens de entrada). Nota: reemplaza a `gemini-embedding-2-preview (en ruta de deprecación)`.
- Chunks de normativa: **18** secciones numeradas (`1,420` tokens totales, promedio `78.9` tok/chunk).
- Chunks de lugares: **117** fichas (sin `LATITUD`/`LONGITUD` en el texto embebido; `9,616` tokens totales, promedio `82.2` tok/ficha).
- **Total indexación inicial:** `11,036` tokens → **`USD 0.002207`** (pago único).

## 3. Comparación de costo: conversación de 6 turnos

Tarifas de referencia: **`gemini-3.1-flash-lite`** (`USD 0.25 / 1M` entrada, `USD 1.50 / 1M` salida), `temperature = 0.0` (determinismo en citas normativas, invocación de herramientas y extracción JSON).

| Estrategia | Tokens entrada (6 turnos) | Tokens salida (6 turnos) | Tokens embeddings (consulta) | Costo / conv (USD) | Costo 1 000 conv (USD) | Factible en 1M |
|---|---:|---:|---:|---:|---:|---|
| Contexto completo + grafo OSM *(hipotético)* | 13,804,569 | 1,920 | 0 | $3.45402 | $3454.02 | No (desborda 2,3×) |
| Contexto completo (KB + 117 fichas / turno) | 101,919 | 1,920 | 0 | $0.02836 | $28.36 | Sí (con ruido y mayor latencia) |
| **RAG híbrido + tool determinista** (`k=4` / `k=12`) | **15,599** | **1,920** | **80** | **$0.00680** | **$6.80** | **Sí (recomendado)** |

### Desglose y ahorro observado

- Reducción de tokens de entrada (RAG vs. contexto completo de texto): **84.7%** (`101,919` → `15,599` tokens).
- Reducción de costo total por conversación (incluyendo salida): **76.0%** (`USD 0.02836` → `USD 0.00680`).
- Amortización de la indexación única (`USD 0.002207`): **0.10 conversaciones** (se recupera desde la primera conversación).
- Detalle de tokens recuperados por conversación RAG: normativa `631` tok (2 consultas × `top_k=4`), lugares `1,973` tok (2 consultas × `top_k=12`), salida JSON de `planificar_itinerario` `650` tok.

### Justificación de `temperature = 0.0` y modelo

- **`gemini-3.1-flash-lite`**: baja latencia para streaming SSE, soporte multimodal nativo (placas patrimoniales), *tool calling* confiable y costo muy reducido.
- **`temperature = 0.0`**: minimiza la alucinación en citas de sección normativa, evita inventar precios/distancias y produce JSON consistente en llamadas a herramientas y extracción Few-Shot.
