# Experimento 02 — Normalización de horarios y validación Few-Shot (Clase 3)

_Generado automáticamente el 2026-12-08 03:53 UTC — modo: **offline (auditoría + dry-run Few-Shot)**._

## 1. Resumen de los 48 horarios dentro del BBox del grafo

Total analizado: **48 atractivos** (42 en parroquia Centro Histórico + 6 adyacentes dentro del radio de 1,8 km).

| Modo de horario (`ScheduleMode`) | Cantidad | Descripción |
|---|---:|---|
| `fixed` | 38 | Rangos horarios explícitos por día de semana |
| `by_event` | 4 | Según función, evento o activación cultural |
| `always_open` | 3 | Abierto 24 horas (plazas y espacios públicos) |
| `december_reservation` | 1 | Abre únicamente en diciembre bajo reserva |
| `mass_only` | 1 | Solo eucaristías (no visitable con fines turísticos, Rec §3) |
| `parish_office` | 1 | Horario de despacho parroquial |

## 2. Patrones complejos detectados en las fichas del Geoportal

| Patrón | Cantidad | Atractivos (ID) |
|---|---:|---|
| Cierre partido al mediodía (≥ 2 intervalos/día) | 4 | `ATR-019`, `ATR-022`, `ATR-025`, `ATR-146` |
| Tokens pegados sin espacio (ej. `domingo09:00`) | 2 | `ATR-015`, `ATR-029` |
| Restricción explícita `último ingreso` | 3 | `ATR-004`, `ATR-014`, `ATR-147` |
| Días bajo reserva (`reservation_weekdays`) | 1 | `ATR-211` |
| Museos del Centro Histórico cerrados los lunes | 15 | `ATR-004`, `ATR-006`, `ATR-009`, `ATR-010`, `ATR-011`, `ATR-013`, `ATR-014`, `ATR-015`, `ATR-016`, `ATR-018`, `ATR-020`, `ATR-024`, `ATR-027`, `ATR-029`, `ATR-211` |

### Detalle de casos borde dentro del BBox

| ID | Atractivo | Modo | Patrón destacado | Texto original de la ficha |
|---|---|---|---|---|
| `ATR-003` | Centro Cultural Itchimbía | `by_event` | modo by_event | `Abren con eventos programados` |
| `ATR-004` | Centro Cultural Metropolitano | `fixed` | último ingreso (15:30, 16:30) | `Miércoles a viernes 09:00 a 16:00 último ingreso 15:30 Sábados y domingos, de 10:00 a 17:00 último ingreso 16:30` |
| `ATR-014` | Museo del Carmen Alto | `fixed` | último ingreso (16:00, 17:00) | `Miércoles a viernes 08:30 a 16:30 último ingreso 16:00 Fines de semana y feriados 09:30 a 17:30 último ingreso 17:00` |
| `ATR-015` | Museo de La Defensa Casa de Sucre | `fixed` | tokens pegados | `Martes a domingo09:00 a 16:30` |
| `ATR-019` | Museo Franciscano del Padre Almeida | `fixed` | cierre mediodía | `De lunes a sábado de: 09h00 a 13h00, 14h00 a 17h00. Domingo de: 09h00 a 13h00.` |
| `ATR-022` | Museo de Santo Domingo Fray Pedro Bedón | `fixed` | cierre mediodía | `Lunes a Viernes de 9:00 a 13:30 14:30 a 17:00 Sábados 9:00 a 14:00` |
| `ATR-025` | Museo Miguel de Santiago Convento de San Agustín | `fixed` | cierre mediodía | `Lunes a viernes 09h00 a 12h30 y 14h00 a 17h00 sábados de 09h00 a 12h30` |
| `ATR-029` | Museo del Banco Central del Ecuador | `fixed` | tokens pegados | `Martes a viernes 09h00 a 17h00sábados, domingos y feriados 10h00 a 16h00` |
| `ATR-038` | Teatro Sucre | `by_event` | modo by_event | `Varían dependiendo de la función a presentarse` |
| `ATR-039` | Teatro Variedades | `by_event` | modo by_event | `Varían dependiendo de la función a presentarse` |
| `ATR-066` | Iglesia El Belén | `parish_office` | modo parish_office | `Para consultas, el despacho parroquial atiende los martes, jueves y domingos de 10h00 a 15h00, con misas en los mismos días a las 10h00 y 11h00` |
| `ATR-081` | Convento del Carmen Bajo | `december_reservation` | modo december_reservation | `Convento abre solo en Diciembre y bajo reservaciones` |
| `ATR-084` | Iglesia El Tejar | `by_event` | modo by_event | `Convento abre bajo activaciones de gestores culturales` |
| `ATR-098` | Iglesia de Santa Clara | `mass_only` | modo mass_only | `Iglesia abierta solo para eucaristias de lunes a viernes. 07:00` |
| `ATR-146` | Museo del Observatorio Astronómico de Quito | `fixed` | cierre mediodía | `Lunes a viernes de 09:00 a 13:00 y de 14:00 a 17:00; sábados de 09:00 a 14:00` |
| `ATR-147` | Museo Interactivo de Ciencia MIC | `fixed` | último ingreso (15:00, 16:00) | `Miércoles a viernes 08h00 a 16h00 (último ingreso 15h00). Fines de semana y feriados: 09h00 a 17h00 (último ingreso 16h00)` |
| `ATR-148` | Plaza Grande | `always_open` | modo always_open | `24 horas abierto` |
| `ATR-150` | Plaza de Santo Domingo | `always_open` | modo always_open | `24 horas abierto` |
| `ATR-151` | Plaza de Santa Clara | `always_open` | modo always_open | `24 horas abierto` |
| `ATR-211` | Museo Casa del Alabado | `fixed` | reserva: lunes, martes | `Miércoles a domingo 9h00 a 17h00 Lunes y martes bajo reserva` |

## 3. Verificación offline de `parse_llm_schedule_json()` (Few-Shot JSON)

Se valida que el parser JSON de salida del prompt Few-Shot (`build_few_shot_schedule_prompt`) produzca objetos `ScheduleSpec` idénticos al parser determinista `parse_schedule()` (incluyendo limpieza de bloques ```` ```json ````).

| Caso de prueba Few-Shot | Modo extraído | Coincidencia exacta vs. `parse_schedule()` |
|---|---|---|
| ATR-004 (último ingreso + bloque fin de semana) | `fixed` | Sí |
| ATR-025 (cierre partido al mediodía) | `fixed` | Sí |
| ATR-015 (tokens pegados sin espacio) | `fixed` | Sí |
| Reserva parcial (lunes y martes bajo reserva) | `fixed` | Sí |
| ATR-098 (solo eucaristías / mass_only) | `mass_only` | Sí |

**Resultado dry-run offline:** **5/5** (`100.0%`) coincidencias exactas.

## 4. Evaluación en vivo con Gemini (`--live`)

_No ejecutada en esta corrida offline._ Para medir la concordancia exacta frente a Gemini con `GOOGLE_API_KEY` configurada:

```bash
cd backend && uv run python ../experiments/02_schedule_few_shot.py --live --sample 10
```
