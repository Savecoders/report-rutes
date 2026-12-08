# Experimento 05 — Exactitud vs. fuerza bruta y benchmark de solvers OPTW

_Generado automáticamente el 2026-12-08 03:53 UTC usando matrices Dijkstra exactas `48×48`._

## 1. Prueba de exactitud: fuerza bruta sin poda vs. Branch-and-Bound

Instancia real del Centro Histórico (miércoles `2026-12-09`, inicio `09:30` en Plaza Grande, fuera de la franja de almuerzo `13:00–14:30` para comparar enumeración pura de permutaciones de longitud `1..N` bajo idénticas restricciones horarias y racha máxima de 2 museos grandes).

| `N` | Presupuesto | Óptimo Fuerza Bruta | Secuencias FB | Tiempo FB (ms) | Óptimo B&B | Estados B&B | Tiempo B&B (ms) | Reducción estados | Aceleración | Exacto |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 6 | 150 min | **3.2100** | 1,956 | 15.49 | **3.2100** | 133 | 0.49 | 93.2% | 31.4× | Sí |
| 7 | 180 min | **4.0000** | 13,699 | 133.59 | **4.0000** | 529 | 1.49 | 96.1% | 89.4× | Sí |

## 2. Benchmark triple: Voraz vs. Branch-and-Bound vs. OR-Tools (`N ∈ {8, 9, 10}`)

### Escenario (a) — Miércoles — escenario del video (`10:00`, `240 min`, sin teatros)

| `N` (entrada) | Elegibles | Solver | Paradas | Interés total | Gap vs. óptimo | Min usados | Entradas (USD) | Taxi (USD) | Tiempo (ms) | Estados |
|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | 8 | Heurística voraz (interés/min) | 5 | 4.0400 | 0.00% | 225.0 | $18.00 | $0.00 | 0.16 | 26 |
| 8 | 8 | Exacto (Branch-and-Bound) | 5 | 4.0400 | 0.00% | 225.0 | $18.00 | $0.00 | 4.25 | 857 |
| 8 | 8 | Google OR-Tools (AddDisjunction) | 4 | 3.3800 | 16.34% | 225.0 | $14.00 | $0.00 | 1503.68 | 8,933 |
| 9 | 9 | Heurística voraz (interés/min) | 5 | 4.0400 | 0.00% | 225.0 | $18.00 | $0.00 | 0.16 | 31 |
| 9 | 9 | Exacto (Branch-and-Bound) | 5 | 4.0400 | 0.00% | 225.0 | $18.00 | $0.00 | 6.31 | 1,551 |
| 9 | 9 | Google OR-Tools (AddDisjunction) | 4 | 3.3800 | 16.34% | 225.0 | $14.00 | $0.00 | 1501.12 | 8,128 |
| 10 | 10 | Heurística voraz (interés/min) | 5 | 3.9400 | 15.81% | 225.0 | $15.00 | $0.00 | 0.20 | 41 |
| 10 | 10 | Exacto (Branch-and-Bound) | 6 | 4.6800 | 0.00% | 237.5 | $18.00 | $0.00 | 11.97 | 2,995 |
| 10 | 10 | Google OR-Tools (AddDisjunction) | 5 | 4.0400 | 13.68% | 225.0 | $18.00 | $0.00 | 1500.31 | 6,697 |

### Escenario (b) — Lunes — museos cerrados (`10:00`, `240 min`)

| `N` (entrada) | Elegibles | Solver | Paradas | Interés total | Gap vs. óptimo | Min usados | Entradas (USD) | Taxi (USD) | Tiempo (ms) | Estados |
|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | 5 | Heurística voraz (interés/min) | 5 | 3.9900 | 0.00% | 225.0 | $18.00 | $0.00 | 0.09 | 11 |
| 8 | 5 | Exacto (Branch-and-Bound) | 5 | 3.9900 | 0.00% | 225.0 | $18.00 | $0.00 | 0.62 | 180 |
| 8 | 5 | Google OR-Tools (AddDisjunction) | 5 | 3.9900 | 0.00% | 225.0 | $18.00 | $0.00 | 1500.99 | 11,682 |
| 9 | 6 | Heurística voraz (interés/min) | 5 | 4.1300 | 15.20% | 225.0 | $20.00 | $0.00 | 0.12 | 17 |
| 9 | 6 | Exacto (Branch-and-Bound) | 6 | 4.8700 | 0.00% | 237.6 | $23.00 | $0.00 | 2.25 | 594 |
| 9 | 6 | Google OR-Tools (AddDisjunction) | 6 | 4.8700 | 0.00% | 237.6 | $23.00 | $0.00 | 1500.96 | 4,280 |
| 10 | 7 | Heurística voraz (interés/min) | 5 | 4.1300 | 15.20% | 225.0 | $20.00 | $0.00 | 0.14 | 23 |
| 10 | 7 | Exacto (Branch-and-Bound) | 6 | 4.8700 | 0.00% | 237.6 | $23.00 | $0.00 | 5.73 | 1,518 |
| 10 | 7 | Google OR-Tools (AddDisjunction) | 6 | 4.8700 | 0.00% | 237.6 | $23.00 | $0.00 | 1501.05 | 3,739 |

### Escenario (c) — Silla de ruedas (`10:00`, `240 min`, sin gradas/La Ronda/San Juan)

| `N` (entrada) | Elegibles | Solver | Paradas | Interés total | Gap vs. óptimo | Min usados | Entradas (USD) | Taxi (USD) | Tiempo (ms) | Estados |
|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | 7 | Heurística voraz (interés/min) | 6 | 4.6400 | 0.00% | 225.0 | $15.00 | $0.00 | 0.14 | 22 |
| 8 | 7 | Exacto (Branch-and-Bound) | 6 | 4.6400 | 0.00% | 225.0 | $15.00 | $0.00 | 5.41 | 1,540 |
| 8 | 7 | Google OR-Tools (AddDisjunction) | 5 | 4.0500 | 12.72% | 225.0 | $14.00 | $0.00 | 1501.18 | 8,274 |
| 9 | 7 | Heurística voraz (interés/min) | 6 | 4.6400 | 0.00% | 225.0 | $15.00 | $0.00 | 0.13 | 22 |
| 9 | 7 | Exacto (Branch-and-Bound) | 6 | 4.6400 | 0.00% | 225.0 | $15.00 | $0.00 | 5.76 | 1,540 |
| 9 | 7 | Google OR-Tools (AddDisjunction) | 5 | 4.0500 | 12.72% | 225.0 | $14.00 | $0.00 | 1501.04 | 8,247 |
| 10 | 8 | Heurística voraz (interés/min) | 6 | 4.5100 | 15.54% | 225.0 | $10.00 | $0.00 | 0.16 | 28 |
| 10 | 8 | Exacto (Branch-and-Bound) | 7 | 5.3400 | 0.00% | 238.7 | $15.00 | $0.00 | 15.09 | 4,165 |
| 10 | 8 | Google OR-Tools (AddDisjunction) | 5 | 4.0900 | 23.41% | 232.7 | $14.00 | $0.00 | 1501.05 | 8,079 |

### Escenario (d) — Lluvia + El Panecillo en taxi (`10:00`, `240 min`, `ATR-008` obligatorio)

| `N` (entrada) | Elegibles | Solver | Paradas | Interés total | Gap vs. óptimo | Min usados | Entradas (USD) | Taxi (USD) | Tiempo (ms) | Estados |
|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | 7 | Heurística voraz (interés/min) | 4 | 3.3700 | 19.57% | 225.0 | $10.00 | $6.00 | 0.11 | 19 |
| 8 | 7 | Exacto (Branch-and-Bound) | 5 | 4.1900 | 0.00% | 238.4 | $15.00 | $6.00 | 1.48 | 385 |
| 8 | 7 | Google OR-Tools (AddDisjunction) | 5 | 4.1900 | 0.00% | 238.4 | $15.00 | $6.00 | 1501.13 | 6,967 |
| 9 | 7 | Heurística voraz (interés/min) | 4 | 3.3700 | 19.57% | 225.0 | $10.00 | $6.00 | 0.11 | 19 |
| 9 | 7 | Exacto (Branch-and-Bound) | 5 | 4.1900 | 0.00% | 238.4 | $15.00 | $6.00 | 1.68 | 385 |
| 9 | 7 | Google OR-Tools (AddDisjunction) | 5 | 4.1900 | 0.00% | 238.4 | $15.00 | $6.00 | 1501.19 | 6,929 |
| 10 | 8 | Heurística voraz (interés/min) | 4 | 3.3700 | 19.57% | 225.0 | $10.00 | $6.00 | 0.13 | 23 |
| 10 | 8 | Exacto (Branch-and-Bound) | 5 | 4.1900 | 0.00% | 238.4 | $15.00 | $6.00 | 3.74 | 936 |
| 10 | 8 | Google OR-Tools (AddDisjunction) | 5 | 4.1900 | 0.00% | 238.4 | $15.00 | $6.00 | 1501.08 | 6,436 |

### Resumen agregado (12 corridas: 4 escenarios × 3 tamaños `N`)

- **Voraz (`interés/min`)**: brecha promedio de optimalidad **`10.04%`**, brecha máxima **`19.57%`** (rápido, pero subóptimo ante ventanas de almuerzo y cierres).
- **Branch-and-Bound (exacto)**: **`0,00%`** de brecha en todas las instancias; tiempo promedio **`5.36 ms`** (máximo **`15.09 ms`**).
- **Google OR-Tools (`AddDisjunction`)**: brecha promedio **`7.93%`**, brecha máxima **`23.41%`**; tiempo promedio **`1501.23 ms`**.

## 3. Trazabilidad del escenario del video + replanificación con placa (`ATR-085`)

- **Itinerario base (miércoles `10:00`, `240 min`, sin teatros):** 5 paradas, interés **`4.0400`**, `225.0 min`, entradas **`USD 18.00`**.
  - Secuencia: 1. Convento de San Francisco (10:10–10:40) → 2. Catedral Metropolitana de Quito (10:49–11:19) → 3. Iglesia de la Merced (11:28–11:58) → 4. Museo de Arte Colonial (12:04–12:44) → 5. Mercado Central de Quito (13:00–13:45)
- **Tras subir `placa_compania_de_jesus.png` (`ATR-085` obligatorio, `30 min`, `USD 5,00`):** 6 paradas, interés **`4.9100`**, `237.4 min`, entradas **`USD 23.00`**.
  - Secuencia: 1. Catedral Metropolitana de Quito (10:01–10:31) → 2. Iglesia Compañía de Jesús (10:35–11:05) → 3. Casa Museo María Augusta Urrutia (11:05–11:45) → 4. Convento de San Francisco (11:50–12:20) → 5. Iglesia de la Merced (12:26–12:56) → 6. Mercado Central de Quito (13:12–13:57)
  - Paradas propuestas para retirar (menor prioridad): Museo de Arte Colonial
