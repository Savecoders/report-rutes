# Experimento 03 — Fallos de búsqueda semántica y mitigación híbrida (Clase 4)

_Generado automáticamente el 2026-12-08 03:53 UTC — backend evaluado: **`offline_bm25 + hybrid`**._

## 1. Matriz comparativa (baseline ingenuo vs. `HybridRetriever`)

| ID | Consulta | Tipo de fallo | Baseline ingenuo (substring / BM25 puro) | `HybridRetriever` (alias + fuzzy + desambiguación + negación) | Estado |
|---|---|---|---|---|---|
| `F1` | `Museo de Cera` | Nombre popular / alias local | Substring: 0; BM25 top-1: `ATR-011` (Museo de Arte Colonial) | `ATR-009` (Museo Alberto Mena Caamaño, sim=0.97, `alias_exact`) | **Mitigado** |
| `F2` | `Carondelet` | Entidad sin ficha propia | Substring: 0; sin aviso de ficha inexistente | Nota explícita (`unlisted_notes`): sin ficha propia → remite a Plaza Grande (`ATR-148`) | **Mitigado** |
| `F3` | `Yaku Museo del Agua` | Error tipográfico en ficha (`Mueso`) | Substring falla (`0` hits por typo `Mueso` en ficha); BM25 top-1: `ATR-031` (Yaku Parque Mueso del Agua, score=8.22) | `ATR-031` (Yaku Parque Mueso del Agua, sim=0.96, `alias_exact`) | **Mitigado** |
| `F4` | `Iglesia de la Compañía de Jesús` | Variación de artículo («de la») | Substring con «de la»: `0` hits (sin «de la»: `1` hit) | `ATR-085` (Iglesia Compañía de Jesús, sim=0.97, `alias_exact`) | **Mitigado** |
| `F5` | `San Francisco` | Homonimia / ambigüedad | Sin alerta de ambigüedad; elige top-1 arbitrario (`ATR-131`, `ATR-094`, `ATR-023`) | `needs_disambiguation=True` → 3 opciones: `ATR-094`, `ATR-023`, `ATR-131` | **Mitigado** |
| `F6` | `La Ronda` | Calle citada en normativa sin ficha | 0 hits y sin advertencia de accesibilidad (Rec §6) | Nota explícita (`unlisted_notes`): sin ficha propia + advertencia movilidad reducida (Rec §6) | **Mitigado** |
| `F7` | `historia colonial sin teatros` | Negación semántica («sin teatros») | Contamina top-10 con teatros: `ATR-038` (la palabra «teatros» suma similitud) | `7` resultados, **0 teatros** (`excluded_categories=['teatro']`) | **Mitigado** |

## 2. Resumen cuantitativo

- **Baseline ingenuo:** **0/7** casos resueltos correctamente (`0.0%`).
- **`HybridRetriever`:** **7/7** casos resueltos correctamente (`100.0%`).

## 3. Mecanismos de mitigación aplicados (`backend/src/ruta_patrimonial/`)

1. **Diccionario versionado de alias quiteños (`ingestion/overrides.py`)**: mapea nombres populares (*Museo de Cera*, *La Compañía*, *MET*, *El Alabado*) sin modificar las fichas originales.
2. **Coincidencia difusa (`rapidfuzz` `ratio` ≥ 0,82 y `token_set_ratio` ≥ 0,90)**: absorbe errores tipográficos tanto del usuario como del propio Geoportal (`Yaku Parque Mueso del Agua`).
3. **Desambiguación explícita (`AMBIGUOUS_GROUPS` + delta coseno `≤ 0,04`)**: detiene la elección arbitraria en homónimos (*San Francisco*, *Santo Domingo*, *Santa Clara*, *San Agustín*, *El Carmen*).
4. **Registro de entidades sin ficha (`UNLISTED_PLACE_NOTES`)**: evita inventar coordenadas para *Carondelet*, *La Ronda* y *Plaza de San Francisco*.
5. **Filtrado estructurado de negaciones (`excluded_categories`)**: extrae categorías rechazadas (*«sin teatros»*) en un parámetro booleano exacto, dado que la similitud léxica/vectorial atrae precisamente los términos negados.
