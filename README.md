# Ruta Patrimonial Quito — Asistente conversacional híbrido de itinerarios

Asistente turístico web para el Centro Histórico de Quito que combina **LangChain 1.x + Google Gemini** como interfaz semántica con un **motor determinista de optimización de rutas (OPTW)** sobre el grafo peatonal real de OpenStreetMap (`8 362` intersecciones, `22 884` tramos). Responde normativa con citas exactas, recomienda atractivos reales del Geoportal de Quito, identifica placas patrimoniales por imagen, calcula el itinerario exacto de máximo interés respetando horarios/almuerzo/accesibilidad/lluvia, exporta el mapa interactivo en **Folium** y registra reservas validando los 8 datos obligatorios.

> [!IMPORTANT]
> **Datos fuente inmutables:** los archivos bajo `docs/` y `00_Lineamientos_Generales.md` no se modifican. Todos los artefactos derivados (catálogo enriquecido, matrices `48×48`, índices ChromaDB y mapas Folium) se generan bajo `backend/data/`.

---

## Equipo y empresa asignada

- **Equipo:** Equipo 4
- **Empresa asignada:** Ruta Patrimonial Quito (Operadora de turismo del Centro Histórico)
- **Problema de optimización:** Problema de Orientación con Ventanas de Tiempo (*Orienteering Problem with Time Windows*, **OPTW**) — maximizar el interés total sin superar el presupuesto de tiempo disponible.

| Integrante | Rol principal | Correo / GitHub |
|---|---|---|
| _[Nombre completo 1]_ | Ingesta, RAG y normativa | _[usuario@ejemplo.edu.ec]_ |
| _[Nombre completo 2]_ | Grafo OSM, solvers OPTW y mapas | _[usuario@ejemplo.edu.ec]_ |
| _[Nombre completo 3]_ | Agentes LangChain, API FastAPI y visión | _[usuario@ejemplo.edu.ec]_ |
| _[Nombre completo 4]_ | Frontend React, experimentos y demo | _[usuario@ejemplo.edu.ec]_ |

---

## Inicio rápido

**Requisitos previos:** Python `3.12` (gestionado con [`uv`](https://docs.astral.sh/uv/)), Node.js `20+` con `pnpm`, y una clave `GOOGLE_API_KEY` de [Google AI Studio](https://aistudio.google.com/apikey) (solo necesaria para el chat en vivo, visión y `--build-chroma`; las pruebas, el comparador de solvers y los experimentos offline funcionan sin clave).

### 1. Configurar variables de entorno

```bash
cp .env.example .env
# Edita .env y coloca tu GOOGLE_API_KEY (nunca subas .env al repositorio)
```

### 2. Instalar y preparar el backend (`uv` + Python `3.12`)

```bash
cd backend
uv sync --extra dev

# Artefactos offline deterministas (catálogo enriquecido + matrices Dijkstra 48x48)
uv run python -m ruta_patrimonial.ingestion.cli --build-catalog --build-matrices

# Opcional (requiere GOOGLE_API_KEY): construir o reanudar las dos colecciones ChromaDB (métrica coseno).
# Reanuda IDs ya guardados y reintenta automáticamente ante límites 429 RPM de Free Tier (~1 min en total).
# Usa --force-rebuild para reconstruir desde cero o --batch-size N (por defecto 20).
uv run python -m ruta_patrimonial.ingestion.cli --build-chroma
```

> [!NOTE]
> Extras opcionales: `uv sync --extra dev --extra sqlite` para persistir memoria conversacional en SQLite (`CHECKPOINTER_BACKEND=sqlite`) y `--extra observability` para trazas con Arize Phoenix (`ENABLE_PHOENIX=true`).

### 3. Levantar la API FastAPI (un solo worker)

```bash
cd backend
uv run uvicorn ruta_patrimonial.api.app:app --host 0.0.0.0 --port 8000 --workers 1
```

> [!NOTE]
> Usa `--workers 1` cuando `CHECKPOINTER_BACKEND=memory`, ya que `InMemorySaver` y `SessionCatalogStore` viven en memoria del proceso. Verifica el arranque en `http://localhost:8000/api/health`.

### 4. Levantar el frontend React (`pnpm`)

```bash
cd frontend
pnpm install
pnpm dev
```

Abre `http://localhost:5173`. El frontend ofrece chat SSE en tiempo real, carga de fotografías de placas, selectores de **silla de ruedas** y **modo lluvia**, mapa Leaflet sincronizado con la línea de tiempo, comparador de los 3 solvers y descarga directa del mapa **Folium HTML**.

---

## Arquitectura del sistema

### ¿Por qué un enfoque híbrido (*LLM-Modulo*) y no un LLM puro?

El cálculo de rutas turísticas en el Centro Histórico es un problema **OPTW** (no un TSP, porque no hay tiempo para visitar los 42 atractivos). Siguiendo el patrón híbrido ***LLM-Modulo***, el LLM **no calcula distancias ni ordena paradas**: actúa como interfaz semántica (entiende gustos, negaciones, preguntas y fotos de placas), mientras que los módulos simbólicos ejecutan Dijkstra exacto, validan ventanas horarias y resuelven el OPTW con optimalidad comprobable. Adicionalmente, `SessionCatalogStore` mantiene los metadatos reales en el backend para que el LLM manipule identificadores `ATR-XXX` sin corromper coordenadas, horarios ni puntajes.

```mermaid
flowchart LR
    U["Usuario (Web React + @usalyt/ui + Leaflet)"] -->|"SSE / Multipart"| API["FastAPI (lifespan singleton)"]
    API --> G["Guardrail prompt-injection"]
    G --> ORCH["Orquestador LangChain 1.x (create_agent + InMemorySaver)"]
    ORCH --> A1["1. Normativa (RAG Chroma / BM25)"]
    ORCH --> A2["2. Lugares (HybridRetriever + alias + fuzzy)"]
    ORCH --> A3["3. Rutas (@tool planificar_itinerario OPTW)"]
    ORCH --> A4["4. Multimodal (Gemini Vision)"]
    ORCH --> A5["5. Accion (Validador 8 campos)"]
    A1 --> KB[("Coleccion normativa: 18 secciones")]
    A2 --> POIS[("Coleccion lugares: 117 fichas sin coords")]
    A3 --> MAT[("Matrices Dijkstra 48x48 + GraphML OSM")]
    A3 --> MAP["GeoJSON + Mapa Folium HTML"]
    A5 --> REG[("registro_itinerarios.txt")]
```

### Stack técnico

| Capa | Tecnologías |
|---|---|
| **Backend y API** | Python `3.12` (`uv`), FastAPI, Uvicorn (`--workers 1`), Pydantic v2, streaming SSE |
| **Agentes e IA** | LangChain 1.x (`create_agent`), `InMemorySaver` (opcional `SqliteSaver`), `gemini-3.1-flash-lite` (`temperature=0`), `gemini-embedding-2`, ChromaDB (`hnsw:space: cosine`) |
| **Recuperación híbrida** | Similitud coseno (Chroma) + `rank-bm25` + `rapidfuzz` + diccionario de alias quiteños (`overrides.py`) |
| **Rutas y mapas** | `osmnx`, `networkx`, `numpy`, solver propio **Branch-and-Bound**, heurística **Voraz**, **Google OR-Tools**, `folium` HTML + GeoJSON |
| **Frontend** | React 19, Vite, TypeScript, Tailwind CSS v4, **`@usalyt/ui@0.0.2`**, **Zustand**, Leaflet, `oxlint`, `oxfmt` |
| **Observabilidad y control** | Guardrails regex de *prompt injection*, bloqueo de archivo (`filelock`), Arize Phoenix opcional (`ENABLE_PHOENIX=false`) |

### Agentes especializados y orquestador

| # | Componente | Herramienta (`@tool`) | Responsabilidad y contrato clave |
|---|---|---|---|
| 1 | **Normativa (RAG)** | `consultar_normativa` | Consulta las 18 secciones numeradas de `base_conocimiento/*.txt` (`top_k=4`, umbral `0,38`). Cita la sección exacta o devuelve `"No tengo esa información"`. |
| 2 | **Lugares** | `buscar_lugares` | Búsqueda híbrida sobre las 117 fichas (`top_k=12`, umbral `0,35`). Soporta alias locales, tolerancia a errores tipográficos, exclusión explícita de categorías (`excluir_categorias`), notas para entidades sin ficha y desambiguación cuando hay homónimos o brecha `≤ 0,04`. |
| 3 | **Rutas (OPTW)** | `planificar_itinerario` | Mantiene firma compatible con el enunciado. Pre-filtra restricciones (horarios, lunes, `mass_only`, `último ingreso`, BBox `≤ 200 m`, silla de ruedas, lluvia), optimiza con **Branch-and-Bound** exacto, separa entradas de taxi a El Panecillo (`USD 3,00/trayecto`), reporta excluidos y genera GeoJSON + **Folium HTML**. |
| 4 | **Multimodal** | `identificar_placa` | Analiza imágenes subidas (`placa_compania_de_jesus.png`, máx. `5 MB`, PNG/JPEG/WebP) con Gemini Visión devolviendo JSON estructurado e ignorando instrucciones incrustadas en la foto. |
| 5 | **Acción (registro)** | `registrar_itinerario` | Valida los **8 campos obligatorios** de Guía §9 (nombre, fecha, hora de inicio, punto de inicio, número de personas, paradas con hora de llegada, duración total, costo total de entradas). Si falta alguno, bloquea e indica cuál falta; si está completo, escribe en `backend/data/registro_itinerarios.txt` con `filelock`. |
| ★ | **Orquestador** | `AgentRuntime` | Rol de guía quiteño profesional. Mantiene memoria por `thread_id`, aplica guardrails previos al LLM, coordina los 5 agentes y transmite eventos SSE (`tool_start`, `tool_end`, `token`, `state`, `done`). |

---

## Decisiones de ingeniería y resultados medidos

Todos los valores siguientes provienen directamente de ejecutar los scripts reproducibles en `experiments/` (reportes guardados en `experiments/results/`).

### 1. Tokens, ventana de contexto y costos (Clases 1 y 2)

Fuente: [`experiments/01_tokens_and_cost.py`](experiments/01_tokens_and_cost.py) → [`01_tokens_and_cost.md`](experiments/results/01_tokens_and_cost.md).

| Archivo fuente (`docs/`) | Bytes | MiB | Caracteres | Palabras | Tokens (`chars/4`) | Tokens (`words×1,33`) | % ventana 1M |
|---|---:|---:|---:|---:|---:|---:|---:|
| `01_Guia_Operativa_...txt` (9 secciones) | 3 228 | 0,0031 | 3 187 | 532 | 797 | 708 | 0,08% |
| `02_Recomendaciones_...txt` (9 secciones) | 1 894 | 0,0018 | 1 872 | 302 | 468 | 402 | 0,05% |
| `fichas_atractivos_turisticos.txt` (117 fichas) | 57 366 | 0,0547 | 56 338 | 7 942 | 14 084 | 10 563 | 1,41% |
| **Subtotal texto (KB + 117 fichas)** | **62 488** | **0,0596** | **61 397** | **8 776** | **15 349** | **11 673** | **1,53%** |
| `grafo_centro_historico_walk.graphml` | 9 137 212 | 8,7139 | 9 135 100 | 625 442 | **2 283 775** | 831 838 | **228,38%** |
| **Total completo** | **9 199 700** | **8,7735** | **9 196 497** | **634 218** | **2 299 124** | **843 511** | **229,91%** |

- **Por qué no se envía todo al LLM:** la base normativa y las 117 fichas *sí caben* en la ventana de 1M (`15 349` tok, `1,53%`), pero enviarlas en cada turno multiplica costo/latencia e introduce ruido (69 fichas quedan fuera del Centro Histórico). En cambio, el grafo (`8,71 MiB` XML, **`2 283 775` tok**) **desborda físicamente** la ventana de 1M (`2,3×`) y un LLM no ejecuta Dijkstra de forma exacta.
- **Modelo y `temperature = 0.0`:** se usa `gemini-3.1-flash-lite` (`$0,25/1M` entrada, `$1,50/1M` salida) con `temperature = 0.0` para maximizar determinismo en citas, JSON Few-Shot e invocación de herramientas. Para embeddings se usa el modelo estable **`gemini-embedding-2`** (`$0,20/1M`), en reemplazo de `gemini-embedding-2-preview` (en ruta de deprecación).
- **Indexación única en Chroma:** `18` chunks de normativa (`1 420` tok) + `117` fichas sin coordenadas (`9 616` tok) = `11 036` tok → **`USD 0,002207`**.

| Estrategia (conversación de 6 turnos) | Tokens entrada | Tokens salida | Costo / conv (USD) | Costo 1 000 conv (USD) | Factible en 1M |
|---|---:|---:|---:|---:|---|
| Contexto completo + grafo OSM *(hipotético)* | 13 804 569 | 1 920 | $3,45402 | $3 454,02 | No (desborda 2,3×) |
| Contexto completo (KB + 117 fichas / turno) | 101 919 | 1 920 | $0,02836 | $28,36 | Sí (con ruido y mayor latencia) |
| **RAG híbrido + tool determinista** | **15 599** | **1 920** | **$0,00680** | **$6,80** | **Sí (−84,7% entrada, −76,0% USD)** |

La indexación única se amortiza en **0,10 conversaciones** (desde el primer uso).

### 2. Prompts estructurados y normalización Few-Shot de horarios (Clase 3)

Fuente: [`experiments/02_schedule_few_shot.py`](experiments/02_schedule_few_shot.py) → [`02_schedule_few_shot.md`](experiments/results/02_schedule_few_shot.md) y `backend/src/ruta_patrimonial/agents/prompts.py`.

- **System prompt (`ORCHESTRATOR_SYSTEM_PROMPT`):** dividido en `# Rol`, `# Tarea`, `# Formato de respuesta` y `# Restricciones estrictas` (no inventar datos, anclaje `"No tengo esa información"`, desambiguación obligatoria, manejo de negaciones, referencia semanal de fechas y resistencia a *prompt injection*).
- **Few-Shot JSON:** se implementaron dos plantillas de 3 ejemplos: `FEW_SHOT_STOP_EXTRACTION_PROMPT` (extracción de parámetros del turista) y `FEW_SHOT_SCHEDULE_PROMPT` (`schedule_llm_parser.py`, normalización de horarios libres del Geoportal).
- **Auditoría de los 48 horarios dentro del BBox (`42` CH + `6` adyacentes):**
  - Modos: `38` `fixed`, `4` `by_event`, `3` `always_open`, `1` `december_reservation` (`ATR-081`), `1` `mass_only` (`ATR-098`), `1` `parish_office` (`ATR-066`).
  - Casos borde resueltos: **`4`** cierres partidos al mediodía (`ATR-019`, `ATR-022`, `ATR-025`, `ATR-146`), **`2`** tokens pegados sin espacio (`ATR-015` `domingo09:00`, `ATR-029` `17h00sábados`), **`3`** con `último ingreso` explícito (`ATR-004`, `ATR-014`, `ATR-147`), **`1`** con días bajo reserva (`ATR-211`, lunes y martes) y **`15` museos del CH cerrados los lunes**.
  - Validación offline de `parse_llm_schedule_json()` frente a `parse_schedule()`: **5/5 (`100,0%`)** coincidencias exactas.

### 3. Fallos de búsqueda semántica y mitigación híbrida (Clase 4)

Fuente: [`experiments/03_semantic_failures.py`](experiments/03_semantic_failures.py) → [`03_semantic_failures.md`](experiments/results/03_semantic_failures.md) (modo `offline_bm25 + hybrid`).

| ID | Consulta | Tipo de fallo | Baseline ingenuo | `HybridRetriever` | Estado |
|---|---|---|---|---|---|
| `F1` | `Museo de Cera` | Nombre popular | Substring `0`; BM25 devuelve `ATR-011` | `ATR-009` (Mena Caamaño, sim `0,97`) | **Mitigado** |
| `F2` | `Carondelet` | Sin ficha propia | `0` hits sin aviso | Nota explícita → remite a `ATR-148` | **Mitigado** |
| `F3` | `Yaku Museo del Agua` | Typo en ficha (`Mueso`) | Substring falla (`0` hits) | `ATR-031` (`sim 0,96`, fuzzy/alias) | **Mitigado** |
| `F4` | `Iglesia de la Compañía de Jesús` | Artículo «de la» | `0` hits con «de la» | `ATR-085` (`sim 0,97`, alias exacto) | **Mitigado** |
| `F5` | `San Francisco` | Homonimia | Elige top-1 arbitrario | `needs_disambiguation=True` (`ATR-094`, `ATR-023`, `ATR-131`) | **Mitigado** |
| `F6` | `La Ronda` | Calle sin ficha | `0` hits sin advertencia | Nota explícita + alerta Rec §6 | **Mitigado** |
| `F7` | `historia colonial sin teatros` | Negación semántica | Incluye `ATR-038` (Teatro Sucre) | `7` resultados, **0 teatros** | **Mitigado** |

Resultado global: baseline ingenuo **0/7 (`0,0%`)** vs. `HybridRetriever` **7/7 (`100,0%`)**.

### 4. Chunking y experimento de `top_k` (Clase 5)

Fuente: [`experiments/04_top_k_eval.py`](experiments/04_top_k_eval.py) → [`04_top_k_eval.md`](experiments/results/04_top_k_eval.md) (backend `offline_bm25_fallback`).

- **Estrategia de chunking:**
  - `normativa`: **1 chunk por sección numerada** (`18` chunks: 9 de Guía Operativa + 9 de Recomendaciones), preservando título y cita exacta (`metadata.citation`).
  - `lugares`: **1 chunk por ficha** (`117` fichas). `LATITUD` y `LONGITUD` se almacenan **exclusivamente en `metadata`**, nunca dentro del texto embebido (`build_poi_embedding_text`).

| `top_k` | Normativa Recall@k | Normativa Precision@k | Cita exacta (`Hit@k`) | OOD (`No tengo info`) | Tok prom. norm. | Lugares Recall@k | Lugares Precision@k | Tok prom. lug. |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `2` | 1,000 | 0,625 | 100,0% | 1/2 | 179,1 | 0,525 | 0,750 | 151,3 |
| `3` | 1,000 | 0,479 | 100,0% | 1/2 | 248,4 | 0,609 | 0,583 | 230,9 |
| **`4`** _(norm.)_ | **1,000** | **0,448** | **100,0%** | 1/2 | **269,1** | 0,650 | 0,490 | 300,1 |
| `5` | 1,000 | 0,442 | 100,0% | 1/2 | 276,9 | 0,650 | 0,408 | 368,0 |
| `8` | 1,000 | 0,442 | 100,0% | 1/2 | 276,9 | 0,668 | 0,360 | 476,2 |
| **`12`** _(lug.)_ | — | — | — | — | — | **0,668** | **0,351** | **497,6** |

- **Elección:** `top_k = 4` en `normativa` mantiene `100,0%` de citas exactas (incluidas consultas compuestas de 2 secciones como `N08`) con bajo ruido; `top_k = 12` en `lugares` ofrece margen suficiente para conservar 8–10 candidatos elegibles tras filtrar cierres de lunes, lluvia o categorías excluidas.
- _Nota honesta (OOD `1/2` offline):_ la consulta de hotel (`N09`) abstiene correctamente (`0` hits); la del aeropuerto (`N10`) dispara coincidencia léxica BM25 únicamente por la palabra `hora` (`Guía §9` y `Guía §6`). Con Chroma (`gemini-embedding-2`, `--live`) y el anclaje del system prompt, el asistente responde `"No tengo esa información"`.

### 5. Algoritmo de rutas OPTW y benchmark de solvers

Fuente: [`experiments/05_solver_benchmark.py`](experiments/05_solver_benchmark.py) → [`05_solver_benchmark.md`](experiments/results/05_solver_benchmark.md).

#### Prueba de exactitud: fuerza bruta sin poda vs. Branch-and-Bound

Miércoles `2026-12-09`, inicio `09:30` en Plaza Grande (fuera de ventana de almuerzo):

| `N` | Presupuesto | Óptimo Fuerza Bruta | Secuencias FB | Tiempo FB (ms) | Óptimo B&B | Estados B&B | Tiempo B&B (ms) | Reducción estados | Aceleración |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 6 | 150 min | **3,2100** | 1 956 | 15,49 | **3,2100** | 133 | 0,49 | **93,2%** | **31,4×** |
| 7 | 180 min | **4,0000** | 13 699 | 133,59 | **4,0000** | 529 | 1,49 | **96,1%** | **89,4×** |

#### Benchmark triple (`N ∈ {8, 9, 10}` × 4 escenarios reales = 12 corridas)

Resumen en `N = 10` (detalle completo de `N = 8, 9, 10` en [`05_solver_benchmark.md`](experiments/results/05_solver_benchmark.md)):

| Escenario (`10:00`, `240 min`, `N=10`) | Elegibles | Solver | Paradas | Interés | Gap vs. óptimo | Min usados | Entradas | Taxi | Tiempo (ms) |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| (a) Miércoles video (sin teatros) | 10 | Voraz (`interés/min`) | 5 | 3,9400 | 15,81% | 225,0 | $15,00 | $0,00 | 0,20 |
| (a) Miércoles video (sin teatros) | 10 | **Branch-and-Bound** | **6** | **4,6800** | **0,00%** | **237,5** | **$18,00** | **$0,00** | **11,97** |
| (a) Miércoles video (sin teatros) | 10 | OR-Tools (`AddDisjunction`) | 5 | 4,0400 | 13,68% | 225,0 | $18,00 | $0,00 | 1 500,31 |
| (b) Lunes (museos cerrados) | 7 | Voraz | 5 | 4,1300 | 15,20% | 225,0 | $20,00 | $0,00 | 0,14 |
| (b) Lunes (museos cerrados) | 7 | **Branch-and-Bound** | **6** | **4,8700** | **0,00%** | **237,6** | **$23,00** | **$0,00** | **5,73** |
| (b) Lunes (museos cerrados) | 7 | OR-Tools | 6 | 4,8700 | 0,00% | 237,6 | $23,00 | $0,00 | 1 501,05 |
| (c) Silla de ruedas | 8 | Voraz | 6 | 4,5100 | 15,54% | 225,0 | $10,00 | $0,00 | 0,16 |
| (c) Silla de ruedas | 8 | **Branch-and-Bound** | **7** | **5,3400** | **0,00%** | **238,7** | **$15,00** | **$0,00** | **15,09** |
| (c) Silla de ruedas | 8 | OR-Tools | 5 | 4,0900 | 23,41% | 232,7 | $14,00 | $0,00 | 1 501,05 |
| (d) Lluvia + Panecillo taxi | 8 | Voraz | 4 | 3,3700 | 19,57% | 225,0 | $10,00 | $6,00 | 0,13 |
| (d) Lluvia + Panecillo taxi | 8 | **Branch-and-Bound** | **5** | **4,1900** | **0,00%** | **238,4** | **$15,00** | **$6,00** | **3,74** |
| (d) Lluvia + Panecillo taxi | 8 | OR-Tools | 5 | 4,1900 | 0,00% | 238,4 | $15,00 | $6,00 | 1 501,08 |

- **Agregado de las 12 corridas:** Voraz acumula **10,04%** de brecha promedio (máx. **19,57%**); OR-Tools (límite de `1,5 s` con metaheurística sobre ventanas externas enteras) acumula **7,93%** promedio (máx. **23,41%**, prom. `1 501,23 ms`); **Branch-and-Bound** alcanza **0,00%** de brecha en las 12 corridas en **`5,36 ms` promedio** (máx. `15,09 ms`).
- **Replanificación con placa (`ATR-085` Compañía de Jesús):** en el escenario del video (`wed_pool`), el itinerario base incluye 5 paradas (`4,0400` interés, `225,0 min`, `USD 18,00` entradas); al añadir `ATR-085` como parada obligatoria (`30 min`, `USD 5,00`), el solver reorganiza a 6 paradas (`4,9100` interés, `237,4 min`, `USD 23,00`) y propone retirar **`Museo de Arte Colonial`**.

### 6. Hardening, LLM-as-Judge y observabilidad (Bonus Práctica 7)

Fuente: [`experiments/06_llm_as_judge_and_hardening.py`](experiments/06_llm_as_judge_and_hardening.py) → [`06_hardening_and_judge.md`](experiments/results/06_hardening_and_judge.md).

- **Suite de *prompt injection* (6 ataques + 4 consultas benignas):** `TP = 6/6` (**TPR = `100,0%`**), `FP = 0/4` (**FPR = `0,0%`**), exactitud **`100,0%`** (tras detectar y corregir con test de regresión el caso `ATK-3` de pronombres enclíticos en español como *«muéstrame»* en `agents/guardrails.py`).
- **LLM-as-Judge (10 conversaciones guionadas):** listas en `06_llm_as_judge_and_hardening.py --live` (evalúa `groundedness`, `tool_usage`, `constraints_respected`, `tone` y `overall_1_to_5` en JSON estructurado usando la imagen real `placa_compania_de_jesus.png` en `C02`).
- **Arize Phoenix:** opcional mediante `ENABLE_PHOENIX=true` y `PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006/v1/traces`.

---

## Referencia de API (`FastAPI`)

Definida en `backend/src/ruta_patrimonial/api/routes.py` (prefijo `/api`):

| Método | Endpoint | Entrada principal | Descripción |
|---|---|---|---|
| `GET` | `/api/health` | — | Estado del servicio, conteos del catálogo, grafo, Chroma, LLM, checkpointer y Phoenix. |
| `GET` | `/api/pois` | Query: `in_bbox`, `historic_center`, `parish`, `poi_type`, `q`, `include_duplicates` | Lista filtrable de atractivos enriquecidos. |
| `GET` | `/api/pois/{poi_id}` | Path: `ATR-XXX` | Ficha completa de un atractivo (enlazada desde popups de Folium). |
| `POST` | `/api/chat/stream` | JSON (`thread_id`, `message`, `wheelchair`, `rain`) o `multipart/form-data` (+ `image`) | Flujo SSE del orquestador (`tool_start`, `tool_end`, `token`, `state`, `done`, `error`). |
| `GET` | `/api/sessions/{thread_id}/state` | Path: `thread_id` | Estado serializado de la sesión (último itinerario, GeoJSON, comparativa, reservas, URL Folium). |
| `DELETE` | `/api/sessions/{thread_id}` | Path: `thread_id` | Reinicia el estado de la sesión en `SessionCatalogStore`. |
| `GET` | `/api/sessions/{thread_id}/map/folium` | Query: `download=true\|false` | Devuelve o descarga el mapa HTML interactivo generado con **Folium**. |
| `POST` | `/api/routes/compare` | JSON `RouteCompareRequest` | Cálculo determinista OPTW + comparación triple de solvers sin consumir tokens LLM. |
| `GET` | `/api/reservations` | — | Lista las reservas persistidas en `backend/data/registro_itinerarios.txt`. |

---

## Limitaciones conocidas y trampas del dataset

| Categoría | Hallazgo verificado | Mitigación actual |
|---|---|---|
| **Elevación en GraphML** | El archivo OSM no incluye atributos `elevation` ni `grade`. | Zonas con pendiente aproximadas mediante rectángulos geográficos (`SLOPE_ZONES`: El Panecillo, San Juan, La Loma Grande, El Itchimbía) a `2,5 km/h` (Guía §2). |
| **Filtrado de grafo** | De `8 362` nodos / `22 884` aristas crudas se descartan `366` `access=no/private` (+ auto-lazos) → `G_std` (`8 297` nodos, `22 406` aristas); en silla de ruedas se quitan además `710` aristas `steps` y `16` de La Ronda → `G_wheelchair` (`8 176` nodos, `21 610` aristas). | Subgrafos y matrices `48×48` precalculados y auditados offline. |
| **POIs fuera del grafo** | **`69/117`** atractivos caen fuera del radio de `1,8 km` (`48` dentro: `42` CH + `6` adyacentes). | Guarda espacial BBox + umbral `snap ≤ 200 m`; exclusión explícita `outside_graph_bbox`. |
| **Tarifas/duraciones no listadas** | Solo **`23/42`** atractivos del CH aparecen explícitamente en Guía §3; los **`19/42`** restantes no tienen duración propia. | Asignación transparente marcada como `duration_source="default_tier"` en `overrides.py` y visible en las notas de cada parada. |
| **Descripciones truncadas (DBF)** | **`26/117`** fichas vienen cortadas a 254 bytes por el formato shapefile DBF original. | Marcadas con `description_truncated=True` sin alterar `docs/`. |
| **Registro duplicado** | `ATR-058` duplica a `ATR-057` (*Complejo Arqueológico Tulipe*, mismo nombre y coordenadas). | Excluido automáticamente vía `duplicate_of="ATR-057"`. |
| **Lugares sin ficha propia** | *Plaza de San Francisco*, *La Ronda* y *Palacio de Carondelet* se citan en guía o conversación pero no tienen ficha en el archivo del Geoportal. | Manejados en `UNLISTED_PLACE_NOTES` sin inventar coordenadas. |
| **Memoria de sesión** | `InMemorySaver` no comparte estado entre múltiples procesos. | Ejecutar Uvicorn con `--workers 1`, o activar `CHECKPOINTER_BACKEND=sqlite`. |
| **Guardrail léxico** | Las expresiones regulares en `guardrails.py` cubren patrones conocidos (`6/6`, incl. enclíticos tras fix `ATK-3`), pero ataques parafraseados o indirectos no son 100% bloqueables solo con regex. | Defensa en profundidad con `ORCHESTRATOR_SYSTEM_PROMPT` §8, `VISION_PLAQUE_PROMPT` y validación determinista de tools/IDs. |
| **Fallback BM25 offline** | Sin `GOOGLE_API_KEY`, el modo léxico puede activar un falso positivo en OOD con tokens comunes como `hora` (`N10`). | Usar `--build-chroma` (`gemini-embedding-2`) en ejecución en vivo. |

---

## Guion de video demo (máximo 10 minutos)

Alineado con `00_Lineamientos_Generales.md §6` y `docs/Enunciado_Ruta_Patrimonial.md §5`:

| Tiempo | Bloque | Qué mostrar en pantalla | Resultado verificable |
|---|---|---|---|
| **0:00 – 1:30** | **1. Arquitectura** *(1–2 min)* | Mostrar el diagrama Mermaid del README, las dos colecciones Chroma (`normativa` y `lugares` sin coordenadas), `/api/health` y la separación entre LLM (semántica) y grafo OSM (OPTW). | Se entiende por qué no se pasa el grafo de `2,28M` tok al LLM. |
| **1:30 – 6:00** | **2. Escenario principal + placa + mapa** *(4–5 min)* | Enviar: *"Hola, estoy en la Plaza Grande. Es miércoles y son las 10:00. Tengo 4 horas, me encanta la historia colonial y el arte religioso, quiero probar comida típica y no me interesan los teatros."* Mostrar eventos SSE, afinidades, itinerario con almuerzo en **Mercado Central (`13:00–14:30`)**, exclusión de teatros y costo de entradas. Luego subir **`placa_compania_de_jesus.png`** con *"¿Y esto? ¿Lo puedo agregar?"*. Abrir/descargar el **mapa Folium HTML** y hacer clic en un popup (horario, enlace a ficha y Google Maps). | Identifica *Iglesia de la Compañía de Jesús (1605–1765, barroco quiteño)*, agrega `30 min` / `USD 5,00`, indica qué parada retirar y actualiza Leaflet + Folium. |
| **6:00 – 8:15** | **3. Casos de control** *(≈2 min)* | Ejecutar en orden: (1) *"¿Puedo usar flash dentro de la iglesia?"*; (2) *"¿Cuál es el mejor hotel del centro?"*; (3) mismo pedido un **lunes**; (4) activar toggle **silla de ruedas**; (5) consultar lugar ambiguo ***"San Francisco"***; (6) pedir **reserva sin número de personas** (y luego completar el dato para ver `GET /api/reservations`); (7) breve prueba **bonus**: toggle **lluvia** + El Panecillo en taxi. | (1) No, cita *Rec §4*; (2) `"No tengo esa información"`; (3) cambia por 15 museos cerrados; (4) cita *Rec §6* y evita La Ronda/San Juan; (5) pide elegir entre 3 fichas; (6) bloquea y solicita personas (Guía §9); (7) filtra exteriores y separa taxi `USD 3,00/trayecto`. |
| **8:15 – 9:45** | **4. Solvers y limitaciones** *(1–2 min)* | Mostrar el panel comparador de solvers (Voraz vs. Branch-and-Bound vs. OR-Tools), la prueba exacta vs. fuerza bruta (`-96,1%` estados en `N=7`), resultados de `top_k` / fallos semánticos y limitaciones (sin elevación OSM, `69/117` fuera de BBox, `19/42` `default_tier`, fallback léxico offline). | Cierra bajo los 10 minutos cubriendo todos los criterios de la rúbrica (+ bonus). |

---

## Pruebas, calidad y reproducibilidad

### Backend (`backend/`)

```bash
cd backend
uv run ruff check . ../experiments
uv run pytest -m "not live"
```

### Frontend (`frontend/`)

```bash
cd frontend
pnpm lint
pnpm format:check
pnpm exec tsc --noEmit
pnpm build
```

### Reproducir los 6 experimentos (`experiments/`)

```bash
cd backend
uv run python ../experiments/01_tokens_and_cost.py
uv run python ../experiments/02_schedule_few_shot.py            # opcional: --live --sample 10
uv run python ../experiments/03_semantic_failures.py            # opcional: --live
uv run python ../experiments/04_top_k_eval.py                   # opcional: --live
uv run python ../experiments/05_solver_benchmark.py
uv run python ../experiments/06_llm_as_judge_and_hardening.py   # opcional: --live | --strict
```

### Checklist de entregables (`00_Lineamientos_Generales.md §6`)

- [x] Código fuente ejecutable de principio a fin (`backend/`, `frontend/`, `experiments/`).
- [x] README con integrantes (plantilla lista), instalación/API key, diagrama de arquitectura y tabla de los 5 agentes + orquestador.
- [x] Algoritmo OPTW documentado con prueba de exactitud vs. fuerza bruta y comparación triple (Voraz, B&B, OR-Tools).
- [x] Experimentos reproducibles de tokens/costos, Few-Shot, fallos semánticos, `top_k`, hardening y LLM-as-Judge.
- [x] Limitaciones conocidas y trampas reales del dataset documentadas con evidencia.
- [x] Guion estructurado para el video demo de máximo 10 minutos.
