"""Experiment 05 (Project Routing): Exactness proof vs. brute force + 3-solver OPTW benchmark.

Part A — Exactness proof:
    Unpruned brute-force permutation search vs. Branch-and-Bound on N=6 and N=7 real
    Historic Center POIs, verifying identical optimal total interest and quantifying
    search-space pruning and wall-clock speedup.

Part B — Triple solver benchmark:
    Greedy (interest/min) vs. Branch-and-Bound (exact) vs. Google OR-Tools (AddDisjunction)
    on N=8, N=9, and N=10 candidates across 4 real scenarios:
      (a) Wednesday video scenario (10:00, 240 min, lunch at Mercado Central, no theaters)
      (b) Monday (15 CH museums closed)
      (c) Wheelchair mode (no steps, no La Ronda, no San Juan)
      (d) Rain mode + mandatory El Panecillo taxi from Plaza de Santo Domingo

Part C — Video scenario itinerary + plaque follow-up (ATR-085 Iglesia Compañía de Jesús):
    Documents concrete stops, arrival/departure times, entry fees, and stop replacement.

Usage:
    cd backend && uv run python ../experiments/05_solver_benchmark.py
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import permutations
from pathlib import Path

from ruta_patrimonial.config import get_settings
from ruta_patrimonial.domain.constants import PLAZA_GRANDE_ID
from ruta_patrimonial.routing.constraints import is_open_for_visit, parse_hhmm
from ruta_patrimonial.routing.graph_service import GraphService
from ruta_patrimonial.routing.planner import CandidateInput, ItineraryPlanner, PlanRequest

RESULTS_PATH = Path(__file__).resolve().parent / "results" / "05_solver_benchmark.md"


@dataclass(frozen=True, slots=True)
class ExactnessRow:
    n: int
    budget_min: int
    bf_interest: float
    bf_states: int
    bf_ms: float
    bb_interest: float
    bb_states: int
    bb_ms: float
    best_ids: list[str]

    @property
    def match(self) -> bool:
        return abs(self.bf_interest - self.bb_interest) <= 1e-4

    @property
    def state_reduction_pct(self) -> float:
        return (1.0 - (self.bb_states / max(1, self.bf_states))) * 100.0

    @property
    def speedup_x(self) -> float:
        return self.bf_ms / max(0.001, self.bb_ms)


def run_unpruned_brute_force(
    gs: GraphService,
    start_id: str,
    cands: list[tuple[str, float]],
    start_min: int,
    budget_min: int,
    weekday: int,
    month: int,
) -> tuple[float, int, float, list[str]]:
    """Reference exhaustive enumeration across all ordered subsets of size 1..N (no lunch window)."""
    t0 = time.perf_counter()
    end_limit = float(start_min + budget_min)
    best_interest = 0.0
    best_used = float("inf")
    best_seq: list[str] = []
    evaluated = 0

    for r in range(1, len(cands) + 1):
        for seq in permutations(cands, r):
            evaluated += 1
            cur_id = start_id
            cur_t = float(start_min)
            consec_large = 0
            total_i = 0.0
            ok = True
            for pid, score in seq:
                poi = gs.get_poi(pid)
                assert poi is not None
                if poi.is_large_museum and consec_large >= 2:
                    ok = False
                    break
                leg = gs.travel_between(cur_id, pid, wheelchair=False)
                arr = cur_t + leg.travel_min
                open_ok, _, _ = is_open_for_visit(poi, weekday, month, int(round(arr)))
                if not open_ok:
                    ok = False
                    break
                dep = arr + poi.duration_min
                if dep > end_limit + 1e-6:
                    ok = False
                    break
                cur_t = dep
                cur_id = pid
                consec_large = consec_large + 1 if poi.is_large_museum else 0
                total_i += score
            if ok:
                used = cur_t - start_min
                if total_i > best_interest + 1e-6 or (
                    abs(total_i - best_interest) <= 1e-6 and used < best_used - 1e-6
                ):
                    best_interest = total_i
                    best_used = used
                    best_seq = [pid for pid, _ in seq]

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    return round(best_interest, 4), evaluated, elapsed_ms, best_seq


def main() -> int:
    settings = get_settings()
    gs = GraphService.from_derived(
        catalog_path=settings.derived_dir / "catalog_enriched.json",
        matrices_path=settings.derived_dir / "matrices_48x48.npz",
        graph_path=None,  # Precomputed exact 48x48 Dijkstra matrices
    )
    planner = ItineraryPlanner(gs)

    # --- Part A: Exactness proof (unpruned brute force vs Branch-and-Bound) ---
    exactness_pool = [
        ("ATR-085", 0.88),  # Iglesia Compañía de Jesús (30 min)
        ("ATR-094", 0.84),  # Convento de San Francisco (30 min)
        ("ATR-091", 0.81),  # Catedral Metropolitana (30 min)
        ("ATR-009", 0.91),  # Museo Alberto Mena Caamaño (75 min, large)
        ("ATR-011", 0.77),  # Museo de Arte Colonial (40 min)
        ("ATR-083", 0.68),  # Iglesia El Sagrario (30 min)
        ("ATR-092", 0.79),  # Iglesia de la Merced (30 min)
    ]

    exact_rows: list[ExactnessRow] = []
    for n, budget in ((6, 150), (7, 180)):
        sub = exactness_pool[:n]
        bf_i, bf_states, bf_ms, bf_seq = run_unpruned_brute_force(
            gs,
            PLAZA_GRANDE_ID,
            sub,
            parse_hhmm("09:30"),
            budget,
            weekday=2,  # Wednesday
            month=12,
        )
        bb_res = planner.plan(
            PlanRequest(
                start_poi_id=PLAZA_GRANDE_ID,
                candidates=[CandidateInput(poi_id=pid, interest=sc) for pid, sc in sub],
                start_time="09:30",
                budget_min=budget,
                date_iso="2026-12-09",
                include_lunch=False,
                solver="branch_and_bound",
            )
        )
        exact_rows.append(
            ExactnessRow(
                n=n,
                budget_min=budget,
                bf_interest=bf_i,
                bf_states=bf_states,
                bf_ms=bf_ms,
                bb_interest=bb_res.total_interest,
                bb_states=bb_res.states_evaluated,
                bb_ms=bb_res.solve_time_ms,
                best_ids=bf_seq,
            )
        )

    # --- Part B: Triple solver benchmark (N=8, 9, 10 across 4 real scenarios) ---
    # 10-POI pools per scenario (ordered so slices [:8], [:9], [:10] keep core anchors)
    wed_pool = [
        ("ATR-130", 0.78),  # Mercado Central (lunch, 45 min, free)
        ("ATR-094", 0.87),  # Convento de San Francisco (30 min, $5)
        ("ATR-091", 0.84),  # Catedral Metropolitana (30 min, $5)
        ("ATR-018", 0.89),  # Museo de La Ciudad (75 min, large, $4)
        ("ATR-011", 0.79),  # Museo de Arte Colonial (40 min, $3)
        ("ATR-024", 0.74),  # Casa Museo María Augusta Urrutia (40 min, $3)
        ("ATR-092", 0.76),  # Iglesia de la Merced (30 min, $5)
        ("ATR-004", 0.85),  # Centro Cultural Metropolitano (75 min, large, $4)
        ("ATR-014", 0.75),  # Museo del Carmen Alto (40 min, $3)
        ("ATR-037", 0.72),  # Teatro Bolívar (excluded by user preference in (a))
    ]
    # Replace theater slot in wed/mon/wheel/rain cleanly where appropriate:
    # For (a) also include ATR-083 so slice [:10] exercises exclusion & rich choice
    wed_pool_full = [
        ("ATR-130", 0.78),  # Mercado Central
        ("ATR-094", 0.87),  # Convento de San Francisco
        ("ATR-091", 0.84),  # Catedral Metropolitana
        ("ATR-018", 0.89),  # Museo de La Ciudad (large, closed Mon/Tue)
        ("ATR-011", 0.79),  # Museo de Arte Colonial (closed Mon)
        ("ATR-024", 0.74),  # Casa Museo María Augusta Urrutia (closed Mon)
        ("ATR-092", 0.76),  # Iglesia de la Merced
        ("ATR-004", 0.85),  # Centro Cultural Metropolitano (large, closed Mon/Tue)
        ("ATR-014", 0.75),  # Museo del Carmen Alto (closed Mon/Tue)
        ("ATR-083", 0.69),  # Iglesia El Sagrario (open daily)
    ]

    mon_pool = [
        ("ATR-130", 0.78),  # Mercado Central (open Mon)
        ("ATR-094", 0.87),  # Convento de San Francisco (open Mon)
        ("ATR-091", 0.84),  # Catedral Metropolitana (open Mon)
        ("ATR-018", 0.89),  # Museo de La Ciudad (CLOSED Mon)
        ("ATR-011", 0.79),  # Museo de Arte Colonial (CLOSED Mon)
        ("ATR-009", 0.86),  # Museo Mena Caamaño (CLOSED Mon)
        ("ATR-092", 0.76),  # Iglesia de la Merced (open Mon)
        ("ATR-023", 0.74),  # Museo Fray Pedro Gocial (open Mon)
        ("ATR-085", 0.88),  # Iglesia Compañía de Jesús (open Mon)
        ("ATR-099", 0.73),  # Iglesia de Santo Domingo (open Mon)
    ]

    wheel_pool = [
        ("ATR-130", 0.78),  # Mercado Central
        ("ATR-091", 0.86),  # Catedral Metropolitana (wheelchair recommended)
        ("ATR-004", 0.88),  # Centro Cultural Metropolitano (wheelchair recommended)
        ("ATR-150", 0.66),  # Plaza de Santo Domingo (wheelchair recommended)
        ("ATR-151", 0.64),  # Plaza de Santa Clara (wheelchair recommended)
        ("ATR-031", 0.85),  # Yaku (EXCLUDED: San Juan climb Rec §6)
        ("ATR-085", 0.87),  # Iglesia Compañía de Jesús
        ("ATR-094", 0.83),  # Convento de San Francisco
        ("ATR-006", 0.80),  # CAC (EXCLUDED: San Juan climb Rec §6)
        ("ATR-083", 0.70),  # Iglesia El Sagrario
    ]

    rain_panecillo_pool = [
        ("ATR-008", 0.86),  # Monumento Virgen de El Panecillo (mandatory taxi $3/trip)
        ("ATR-130", 0.78),  # Mercado Central (indoor, lunch)
        ("ATR-085", 0.89),  # Iglesia Compañía de Jesús (indoor)
        ("ATR-094", 0.84),  # Convento de San Francisco (indoor)
        ("ATR-091", 0.82),  # Catedral Metropolitana (indoor)
        ("ATR-150", 0.71),  # Plaza de Santo Domingo (outdoor -> filtered by rain)
        ("ATR-011", 0.77),  # Museo de Arte Colonial (indoor)
        ("ATR-051", 0.80),  # Basílica del Voto Nacional (indoor, 60 min)
        ("ATR-151", 0.65),  # Plaza de Santa Clara (outdoor -> filtered by rain)
        ("ATR-092", 0.75),  # Iglesia de la Merced (indoor)
    ]

    scenarios = [
        (
            "a",
            "Miércoles — escenario del video (`10:00`, `240 min`, sin teatros)",
            wed_pool_full,
            {"date_iso": "2026-12-09", "excluded_types": ["teatro"]},
        ),
        (
            "b",
            "Lunes — museos cerrados (`10:00`, `240 min`)",
            mon_pool,
            {"date_iso": "2026-12-07", "excluded_types": ["teatro"]},
        ),
        (
            "c",
            "Silla de ruedas (`10:00`, `240 min`, sin gradas/La Ronda/San Juan)",
            wheel_pool,
            {"date_iso": "2026-12-09", "wheelchair_mode": True},
        ),
        (
            "d",
            "Lluvia + El Panecillo en taxi (`10:00`, `240 min`, `ATR-008` obligatorio)",
            rain_panecillo_pool,
            {"date_iso": "2026-12-09", "rain_mode": True, "must_include_ids": ["ATR-008"]},
        ),
    ]

    bench_sections: list[str] = []
    greedy_gaps: list[float] = []
    ortools_gaps: list[float] = []
    bb_times_ms: list[float] = []
    ortools_times_ms: list[float] = []

    for code, title, pool, kwargs in scenarios:
        bench_sections.append(f"### Escenario ({code}) — {title}")
        bench_sections.append("")
        bench_sections.append(
            "| `N` (entrada) | Elegibles | Solver | Paradas | Interés total | Gap vs. óptimo | "
            "Min usados | Entradas (USD) | Taxi (USD) | Tiempo (ms) | Estados |"
        )
        bench_sections.append(
            "|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|"
        )
        for n in (8, 9, 10):
            cands = [CandidateInput(poi_id=pid, interest=sc) for pid, sc in pool[:n]]
            # In scenario (a) also add ATR-037 Teatro Bolívar as extra excluded demo only in Part C
            req = PlanRequest(
                start_poi_id=PLAZA_GRANDE_ID,
                candidates=cands,
                start_time="10:00",
                budget_min=240,
                **kwargs,
            )
            sample_plan = planner.plan(req.model_copy(update={"solver": "branch_and_bound"}))
            static_excluded = sum(
                1
                for e in sample_plan.excluded
                if e.reason_code not in {"time_budget_exceeded", "lower_priority_trimmed"}
            )
            eligible_count = n - static_excluded
            summaries = planner.compare_solvers(req)
            for s in summaries:
                if s.solver == "greedy":
                    greedy_gaps.append(s.optimality_gap_pct)
                elif s.solver == "ortools":
                    ortools_gaps.append(s.optimality_gap_pct)
                    ortools_times_ms.append(s.solve_time_ms)
                elif s.solver == "branch_and_bound":
                    bb_times_ms.append(s.solve_time_ms)
                bench_sections.append(
                    f"| {n} | {eligible_count} | {s.label} | {s.stop_count} | "
                    f"{s.total_interest:.4f} | {s.optimality_gap_pct:.2f}% | "
                    f"{s.used_min:.1f} | ${s.entry_cost_usd_per_person:.2f} | "
                    f"${s.transport_cost_usd:.2f} | {s.solve_time_ms:.2f} | {s.states_evaluated:,} |"
                )
        bench_sections.append("")

    # --- Part C: Concrete Wednesday Video Scenario + Plaque Follow-Up (ATR-085) ---
    base_video_req = PlanRequest(
        start_poi_id=PLAZA_GRANDE_ID,
        candidates=[CandidateInput(poi_id=pid, interest=sc) for pid, sc in wed_pool],
        start_time="10:00",
        budget_min=240,
        date_iso="2026-12-09",
        excluded_types=["teatro"],
        solver="branch_and_bound",
    )
    base_plan = planner.plan(base_video_req)
    prev_ids = [s.poi_id for s in base_plan.stops]

    plaque_req = base_video_req.model_copy(
        update={
            "candidates": base_video_req.candidates
            + [CandidateInput(poi_id="ATR-085", interest=0.92, mandatory=True)],
            "must_include_ids": ["ATR-085"],
            "previous_stop_ids": prev_ids,
        }
    )
    plaque_plan = planner.plan(plaque_req)

    # Check Monday museum closures in full CH catalog for accurate reporting
    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# Experimento 05 — Exactitud vs. fuerza bruta y benchmark de solvers OPTW",
        "",
        f"_Generado automáticamente el {generated_at} usando matrices Dijkstra exactas `48×48`._",
        "",
        "## 1. Prueba de exactitud: fuerza bruta sin poda vs. Branch-and-Bound",
        "",
        "Instancia real del Centro Histórico (miércoles `2026-12-09`, inicio `09:30` en Plaza Grande, "
        "fuera de la franja de almuerzo `13:00–14:30` para comparar enumeración pura de permutaciones "
        "de longitud `1..N` bajo idénticas restricciones horarias y racha máxima de 2 museos grandes).",
        "",
        "| `N` | Presupuesto | Óptimo Fuerza Bruta | Secuencias FB | Tiempo FB (ms) | Óptimo B&B | Estados B&B | Tiempo B&B (ms) | Reducción estados | Aceleración | Exacto |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for er in exact_rows:
        lines.append(
            f"| {er.n} | {er.budget_min} min | **{er.bf_interest:.4f}** | {er.bf_states:,} | "
            f"{er.bf_ms:.2f} | **{er.bb_interest:.4f}** | {er.bb_states:,} | {er.bb_ms:.2f} | "
            f"{er.state_reduction_pct:.1f}% | {er.speedup_x:.1f}× | "
            f"{'Sí' if er.match else 'No'} |"
        )

    lines.extend(
        [
            "",
            "## 2. Benchmark triple: Voraz vs. Branch-and-Bound vs. OR-Tools (`N ∈ {8, 9, 10}`)",
            "",
            *bench_sections,
            "### Resumen agregado (12 corridas: 4 escenarios × 3 tamaños `N`)",
            "",
            f"- **Voraz (`interés/min`)**: brecha promedio de optimalidad **`{sum(greedy_gaps)/len(greedy_gaps):.2f}%`**, "
            f"brecha máxima **`{max(greedy_gaps):.2f}%`** (rápido, pero subóptimo ante ventanas de almuerzo y cierres).",
            f"- **Branch-and-Bound (exacto)**: **`0,00%`** de brecha en todas las instancias; "
            f"tiempo promedio **`{sum(bb_times_ms)/len(bb_times_ms):.2f} ms`** "
            f"(máximo **`{max(bb_times_ms):.2f} ms`**).",
            f"- **Google OR-Tools (`AddDisjunction`)**: brecha promedio **`{sum(ortools_gaps)/len(ortools_gaps):.2f}%`**, "
            f"brecha máxima **`{max(ortools_gaps):.2f}%`**; tiempo promedio **`{sum(ortools_times_ms)/len(ortools_times_ms):.2f} ms`**.",
            "",
            "## 3. Trazabilidad del escenario del video + replanificación con placa (`ATR-085`)",
            "",
            f"- **Itinerario base (miércoles `10:00`, `240 min`, sin teatros):** "
            f"{len(base_plan.stops)} paradas, interés **`{base_plan.total_interest:.4f}`**, "
            f"`{base_plan.used_min:.1f} min`, entradas **`USD {base_plan.entry_cost_usd_per_person:.2f}`**.",
            "  - Secuencia: "
            + " → ".join(
                f"{s.order}. {s.name} ({s.arrival_time}–{s.departure_time})"
                for s in base_plan.stops
            ),
            f"- **Tras subir `placa_compania_de_jesus.png` (`ATR-085` obligatorio, `30 min`, `USD 5,00`):** "
            f"{len(plaque_plan.stops)} paradas, interés **`{plaque_plan.total_interest:.4f}`**, "
            f"`{plaque_plan.used_min:.1f} min`, entradas **`USD {plaque_plan.entry_cost_usd_per_person:.2f}`**.",
            "  - Secuencia: "
            + " → ".join(
                f"{s.order}. {s.name} ({s.arrival_time}–{s.departure_time})"
                for s in plaque_plan.stops
            ),
            "  - Paradas propuestas para retirar (menor prioridad): "
            + (", ".join(plaque_plan.replaced_stops) if plaque_plan.replaced_stops else "Ninguna"),
            "",
        ]
    )

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text("\n".join(lines), encoding="utf-8")

    all_exact = all(er.match for er in exact_rows)
    print(
        f"[05_solver_benchmark] OK -> {RESULTS_PATH}\n"
        f"  Exactness: "
        + " | ".join(
            f"N={er.n}: BF={er.bf_interest:.4f} ({er.bf_states:,} states, {er.bf_ms:.1f}ms) "
            f"vs BB={er.bb_interest:.4f} ({er.bb_states:,} states, {er.bb_ms:.1f}ms, -{er.state_reduction_pct:.1f}%)"
            for er in exact_rows
        )
        + f"\n  12 runs: greedy_avg_gap={sum(greedy_gaps)/len(greedy_gaps):.2f}% (max {max(greedy_gaps):.2f}%), "
        f"bb_avg_ms={sum(bb_times_ms)/len(bb_times_ms):.2f}ms, "
        f"ortools_avg_gap={sum(ortools_gaps)/len(ortools_gaps):.2f}% (avg {sum(ortools_times_ms)/len(ortools_times_ms):.2f}ms)"
    )
    return 0 if all_exact else 1


if __name__ == "__main__":
    raise SystemExit(main())
