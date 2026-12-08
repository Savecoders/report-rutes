"""Greedy OPTW heuristic maximizing interest per minute (Enunciado L62)."""

from __future__ import annotations

import time

from ruta_patrimonial.domain.constants import (
    LUNCH_MIN_DURATION_MIN,
    LUNCH_WINDOW_END_MIN,
    LUNCH_WINDOW_START_MIN,
)
from ruta_patrimonial.routing.constraints import (
    exceeds_large_museum_streak,
    is_open_for_visit,
)
from ruta_patrimonial.routing.graph_service import GraphService
from ruta_patrimonial.routing.solvers import SolverItem, SolverOutput, SolverStep

VIRTUAL_LUNCH_ID = "LUNCH-BREAK"


def _pick_lunch_item(items: list[SolverItem], visited: set[str]) -> SolverItem | None:
    markets = [it for it in items if it.is_lunch_candidate and it.poi.id not in visited]
    if not markets:
        return None
    return max(markets, key=lambda it: it.interest)


def solve_greedy(
    graph_service: GraphService,
    start_id: str,
    items: list[SolverItem],
    start_min: int,
    budget_min: int,
    weekday: int,
    month: int,
    wheelchair: bool = False,
    lunch_required: bool = False,
) -> SolverOutput:
    """Constructive heuristic picking highest interest/(travel+visit) at each step."""
    t0 = time.perf_counter()
    end_limit = float(start_min + budget_min)
    latest_lunch_start = min(float(LUNCH_WINDOW_END_MIN), end_limit) - LUNCH_MIN_DURATION_MIN

    cur_id = start_id
    cur_t = float(start_min)
    consec_large = 0
    visited: set[str] = set()
    steps: list[SolverStep] = []
    lunch_done = not lunch_required
    states = 0

    def try_schedule_lunch(force: bool = False) -> bool:
        nonlocal cur_id, cur_t, consec_large, lunch_done, states
        if lunch_done:
            return False
        market = _pick_lunch_item(items, visited)
        if market is not None:
            leg = graph_service.travel_between(cur_id, market.poi.id, wheelchair=wheelchair)
            raw_arr = cur_t + leg.travel_min
            lunch_start = max(raw_arr, float(LUNCH_WINDOW_START_MIN))
            dep = lunch_start + max(market.poi.duration_min, LUNCH_MIN_DURATION_MIN)
            ok_open, _, _ = is_open_for_visit(market.poi, weekday, month, int(round(lunch_start)))
            if ok_open and lunch_start <= latest_lunch_start + 1e-6 and dep <= end_limit + 1e-6 and (force or raw_arr >= LUNCH_WINDOW_START_MIN - 20):
                states += 1
                steps.append(
                    SolverStep(
                        poi_id=market.poi.id,
                        arrival_min=lunch_start,
                        departure_min=dep,
                        travel_min=leg.travel_min,
                        distance_m=leg.distance_m,
                        travel_mode=leg.travel_mode,
                        transport_cost_usd=leg.transport_cost_usd,
                        interest=market.interest,
                        is_lunch=True,
                    )
                )
                visited.add(market.poi.id)
                cur_id = market.poi.id
                cur_t = dep
                consec_large = 0
                lunch_done = True
                return True

        # Fallback virtual lunch pause
        lunch_start = max(cur_t, float(LUNCH_WINDOW_START_MIN))
        dep = lunch_start + LUNCH_MIN_DURATION_MIN
        if lunch_start <= latest_lunch_start + 1e-6 and dep <= end_limit + 1e-6 and (force or cur_t >= LUNCH_WINDOW_START_MIN - 15):
            states += 1
            steps.append(
                SolverStep(
                    poi_id=VIRTUAL_LUNCH_ID,
                    arrival_min=lunch_start,
                    departure_min=dep,
                    travel_min=0.0,
                    distance_m=0.0,
                    travel_mode="walk",
                    transport_cost_usd=0.0,
                    interest=0.0,
                    is_lunch=True,
                )
            )
            cur_t = dep
            consec_large = 0
            lunch_done = True
            return True
        return False

    while True:
        if not lunch_done and try_schedule_lunch(force=False):
            continue

        best_item: SolverItem | None = None
        best_ratio = -1.0
        best_leg = None
        best_arr = 0.0
        best_dep = 0.0

        # Reserve time needed if lunch has not yet been taken
        lunch_market = _pick_lunch_item(items, visited) if not lunch_done else None

        for it in items:
            if it.poi.id in visited:
                continue
            if not lunch_done and lunch_market is not None and it.poi.id == lunch_market.poi.id:
                continue  # Reserve dedicated lunch market for the 13:00-14:30 block
            if exceeds_large_museum_streak(consec_large, it.poi):
                continue

            states += 1
            leg = graph_service.travel_between(cur_id, it.poi.id, wheelchair=wheelchair)
            arr = cur_t + leg.travel_min
            dep = arr + it.poi.duration_min
            if dep > end_limit + 1e-6:
                continue

            # Ensure choosing this item still allows taking lunch inside [13:00, 14:30]
            if not lunch_done:
                if lunch_market is not None:
                    to_lunch = graph_service.travel_between(
                        it.poi.id, lunch_market.poi.id, wheelchair=wheelchair
                    ).travel_min
                    if dep + to_lunch > latest_lunch_start + 1e-6:
                        continue
                elif dep > latest_lunch_start + 1e-6:
                    continue

            ok_open, _, _ = is_open_for_visit(it.poi, weekday, month, int(round(arr)))
            if not ok_open:
                continue

            cost_min = max(1.0, leg.travel_min + it.poi.duration_min)
            # Prioritize mandatory stops (e.g. photo plaque insertion) ahead of optional ones
            priority_bonus = 100.0 if it.mandatory else 0.0
            ratio = priority_bonus + (it.interest / cost_min)
            if ratio > best_ratio:
                best_ratio = ratio
                best_item = it
                best_leg = leg
                best_arr = arr
                best_dep = dep

        if best_item is None or best_leg is None:
            if not lunch_done and try_schedule_lunch(force=True):
                continue
            break

        steps.append(
            SolverStep(
                poi_id=best_item.poi.id,
                arrival_min=best_arr,
                departure_min=best_dep,
                travel_min=best_leg.travel_min,
                distance_m=best_leg.distance_m,
                travel_mode=best_leg.travel_mode,
                transport_cost_usd=best_leg.transport_cost_usd,
                interest=best_item.interest,
                is_lunch=False,
            )
        )
        visited.add(best_item.poi.id)
        cur_id = best_item.poi.id
        cur_t = best_dep
        consec_large = consec_large + 1 if best_item.poi.is_large_museum else 0

    total_interest = round(sum(s.interest for s in steps), 6)
    used_min = round(max(0.0, cur_t - start_min), 2) if steps else 0.0
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    return SolverOutput(
        steps=steps,
        total_interest=total_interest,
        used_min=used_min,
        lunch_scheduled=any(s.is_lunch for s in steps),
        solve_time_ms=elapsed_ms,
        states_evaluated=states,
    )
