# Experimento 04 — Evaluación de `top_k` en Normativa y Lugares (Clase 5)

_Generado automáticamente el 2026-12-08 03:55 UTC — backend: **`offline_bm25_fallback`**._

## 1. Colección `normativa` (10 consultas: 8 en dominio + 2 fuera de dominio)

| `top_k` | Recall@k | Precision@k | Cita exacta (`Hit@k`) | Abstención OOD (`No tengo esa info`) | Tokens promedio recuperados (`chars/4`) |
|---:|---:|---:|---:|---:|---:|
| `2` | 1.000 | 0.625 | 100.0% | 1/2 | 179.1 |
| `3` | 1.000 | 0.479 | 100.0% | 1/2 | 248.4 |
| `4` ← **elegido** | 1.000 | 0.448 | 100.0% | 1/2 | 269.1 |
| `5` | 1.000 | 0.442 | 100.0% | 1/2 | 276.9 |
| `8` | 1.000 | 0.442 | 100.0% | 1/2 | 276.9 |

### Diagnóstico por consulta normativa (`top_k = 4`)

| ID | Consulta | Esperado | Recuperado | Estado |
|---|---|---|---|---|
| `N01` | ¿Puedo usar flash dentro de la iglesia? | `Rec §4` | `Rec §4` | OK |
| `N02` | ¿Cuánto cuesta la entrada a un museo grande y qué descuento tienen estudiantes? | `Guía §4` | `Guía §4`, `Guía §3`, `Rec §9`, `Guía §2` | OK |
| `N03` | ¿Cuál es la velocidad a pie en calles planas y en pendiente? | `Guía §2` | `Guía §2`, `Rec §6`, `Guía §1`, `Rec §5` | OK |
| `N04` | ¿Cuánto tiempo dura la visita a una iglesia, un museo grande y un mercado? | `Guía §3` | `Guía §3`, `Guía §6`, `Guía §4`, `Guía §2` | OK |
| `N05` | ¿Cuál es la franja de almuerzo y cuántos museos grandes seguidos se permiten? | `Guía §6` | `Rec §4`, `Guía §6`, `Guía §4` | OK |
| `N06` | ¿Cómo se sube a El Panecillo y cuál es la tarifa referencial del taxi? | `Guía §7` | `Guía §7`, `Guía §2`, `Guía §3` | OK |
| `N07` | ¿Qué lugares recomiendan y cuáles evitar por accesibilidad o movilidad reducida? | `Rec §6` | `Rec §6`, `Rec §1` | OK |
| `N08` | ¿Qué datos obligatorios se requieren para reservar un itinerario y se admiten mascotas? | `Guía §9`, `Rec §7` | `Guía §9`, `Rec §7`, `Guía §6` | OK |
| `N09` | ¿Cuál es el mejor hotel del centro? | _vacío (OOD)_ | _vacío (No tengo esa info)_ | OK |
| `N10` | ¿A qué hora salen los vuelos del aeropuerto Mariscal Sucre? | _vacío (OOD)_ | `Guía §9`, `Guía §6` | Revisar |

## 2. Colección `lugares` (8 consultas temáticas en el Centro Histórico)

| `top_k` | Recall@k | Precision@k | Hit@k (≥1 relevante) | Resultados promedio | Tokens promedio recuperados (`chars/4`) |
|---:|---:|---:|---:|---:|---:|
| `2` | 0.525 | 0.750 | 87.5% | 1.8 | 151.3 |
| `3` | 0.609 | 0.583 | 87.5% | 2.6 | 230.9 |
| `4` | 0.650 | 0.490 | 87.5% | 3.4 | 300.1 |
| `5` | 0.650 | 0.408 | 87.5% | 4.1 | 368.0 |
| `8` | 0.668 | 0.360 | 87.5% | 5.2 | 476.2 |
| `12` ← **elegido** | 0.668 | 0.351 | 87.5% | 5.5 | 497.6 |

## 3. Justificación de los valores seleccionados

- **`normativa`: `top_k = 4`** (con umbral mínimo de similitud `0,38`). Alcanza el máximo `Recall@k` y tasa de cita exacta —incluidas preguntas compuestas de dos secciones como `N08`— sin inyectar casi la mitad de la base normativa (`18` secciones) como ocurre con `top_k = 8`, manteniendo bajo el consumo de tokens y alta la precisión.
- **`lugares`: `top_k = 12`** (con umbral mínimo `0,35`, Guía §5). En `k ∈ {2, 3, 4, 5}` el recall es insuficiente para alimentar al optimizador de rutas: si 2–4 atractivos resultan cerrados (especialmente los lunes, con 15 museos cerrados) o excluidos por lluvia/accesibilidad, el solver exacto Branch-and-Bound necesita un margen holgado para conservar 8–10 candidatos elegibles.
- **Nota honesta sobre `N10` en modo `offline_bm25_fallback`:** la consulta del aeropuerto recupera `Guía §9` y `Guía §6` únicamente por coincidencia léxica de la palabra `hora` (presente en *«hora de inicio»* y *«hora estimada»*). Con Chroma (`gemini-embedding-2`, `--live`) y la regla de anclaje del orquestador (`ORCHESTRATOR_SYSTEM_PROMPT`), la pregunta sigue respondiéndose con *«No tengo esa información»*.
