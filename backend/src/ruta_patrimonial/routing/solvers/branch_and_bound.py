"""Exact Branch-and-Bound OPTW solver (equivalent to brute force on top 8-10 POIs)."""

from __future__ import annotations

import time

from ruta_patrimonial.domain.constants import (
    EXACT_SOLVER_MAX_CANDIDATES,
    LUNCH_MIN_DURATION_MIN,
    LUNCH_WINDOW_END_MIN,
    LUNCH_WINDOW_START_MIN,
)
from ruta_patrimonial.routing.constraints import (
    exceeds_large_museum_streak,
    is_open_for_visit,
)
from ruta_patrimonial.routing.graph_service import GraphService, TravelLeg
from ruta_patrimonial.routing.solvers import SolverItem, SolverOutput, SolverStep
from ruta_patrimonial.routing.solvers.greedy import VIRTUAL_LUNCH_ID

_EPS = 1e-6


def solve_branch_and_bound(
    graph_service: GraphService,
    start_id: str,
    items: list[SolverItem],
    start_min: int,
    budget_min: int,
    weekday: int,
    month: int,
    wheelchair: bool = False,
    lunch_required: bool = False,
    max_candidates: int = EXACT_SOLVER_MAX_CANDIDATES,
) -> SolverOutput:
    """Find the globally optimal ordered subset maximizing total interest using admissible pruning."""
    t0 = time.perf_counter()
    end_limit = float(start_min + budget_min)
    latest_lunch_start = min(float(LUNCH_WINDOW_END_MIN), end_limit) - LUNCH_MIN_DURATION_MIN

    # Cap pool to top max_candidates preserving mandatory items and top lunch spot
    mandatory_items = [it for it in items if it.mandatory]
    lunch_items = sorted(
        [it for it in items if it.is_lunch_candidate and not it.mandatory],
        key=lambda x: x.interest,
        reverse=True,
    )
    other_items = sorted(
        [it for it in items if not it.mandatory and not it.is_lunch_candidate],
        key=lambda x: x.interest,
        reverse=True,
    )

    selected: list[SolverItem] = list(mandatory_items)
    if lunch_required and lunch_items:
        selected.append(lunch_items[0])
        other_items = sorted(other_items + lunch_items[1:], key=lambda x: x.interest, reverse=True)
    else:
        other_items = sorted(other_items + lunch_items, key=lambda x: x.interest, reverse=True)

    for it in other_items:
        if len(selected) >= max_candidates:
            break
        selected.append(it)

    n = len(selected)
    # Order indices by descending interest/duration density for tighter fractional upper bound
    density_order = sorted(
        range(n),
        key=lambda idx: selected[idx].interest / max(1, selected[idx].poi.duration_min),
        reverse=True,
    )
    selected = [selected[i] for i in density_order]

    mandatory_mask = 0
    for i, it in enumerate(selected):
        if it.mandatory:
            mandatory_mask |= 1 << i

    has_market_lunch = any(it.is_lunch_candidate for it in selected)
    # Pre-cache travel legs between start (index n) and items 0..n-1
    ids = [it.poi.id for it in selected] + [start_id]
    legs: list[list[TravelLeg]] = [
        [graph_service.travel_between(ids[a], ids[b], wheelchair=wheelchair) for b in range(n + 1)]
        for a in range(n + 1)
    ]

    durations = [it.poi.duration_min for it in selected]
    interests = [it.interest for it in selected]
    is_lunch_cand = [it.is_lunch_candidate for it in selected]
    pois = [it.poi for it in selected]

    best_interest = -1.0
    best_used = float("inf")
    best_cost = float("inf")
    best_steps: list[SolverStep] = []
    states = 0

    current_steps: list[SolverStep] = []

    def has_remaining_market(used_mask: int) -> bool:
        return any(is_lunch_cand[j] and not (used_mask & (1 << j)) for j in range(n))

    def upper_bound(used_mask: int, remaining_min: float, lunch_done: bool) -> float:
        """Admissible fractional-knapsack upper bound ignoring positive travel times."""
        cap = remaining_min
        if lunch_required and not lunch_done and not has_remaining_market(used_mask):
            cap -= LUNCH_MIN_DURATION_MIN
        if cap <= 0:
            return 0.0
        ub = 0.0
        for i in range(n):
            if used_mask & (1 << i):
                continue
            d = durations[i]
            if d <= cap:
                ub += interests[i]
                cap -= d
            else:
                ub += interests[i] * (cap / d)
                break
        return ub

    def record_if_better(total_i: float, cur_t: float, total_cost: float, used_mask: int, lunch_done: bool) -> None:
        nonlocal best_interest, best_used, best_cost, best_steps
        if (used_mask & mandatory_mask) != mandatory_mask:
            return
        if lunch_required and not lunch_done:
            return
        used = max(0.0, cur_t - start_min) if current_steps else 0.0
        if (
            total_i > best_interest + _EPS
            or (abs(total_i - best_interest) <= _EPS and used < best_used - _EPS)
            or (
                abs(total_i - best_interest) <= _EPS
                and abs(used - best_used) <= _EPS
                and total_cost < best_cost - _EPS
            )
        ):
            best_interest = total_i
            best_used = used
            best_cost = total_cost
            best_steps = list(current_steps)

    def dfs(
        cur_idx: int,
        cur_t: float,
        used_mask: int,
        consec_large: int,
        total_i: float,
        total_cost: float,
        lunch_done: bool,
    ) -> None:
        nonlocal states
        states += 1

        record_if_better(total_i, cur_t, total_cost, used_mask, lunch_done)

        rem = end_limit - cur_t
        if rem <= _EPS:
            return

        # Mandatory time feasibility prune (optimistic: sum of remaining mandatory visit durations)
        rem_mand_dur = 0
        rem_mand = mandatory_mask & ~used_mask
        if rem_mand:
            for i in range(n):
                if rem_mand & (1 << i):
                    rem_mand_dur += durations[i]
            if rem_mand_dur > rem + _EPS:
                return

        if lunch_required and not lunch_done and cur_t > latest_lunch_start + _EPS:
            return

        if total_i + upper_bound(used_mask, rem, lunch_done) < best_interest - _EPS:
            return

        # Option A: virtual lunch pause if no unvisited market remains in selected candidates
        if lunch_required and not lunch_done and (not has_market_lunch or not has_remaining_market(used_mask)):
            l_start = max(cur_t, float(LUNCH_WINDOW_START_MIN))
            l_dep = l_start + LUNCH_MIN_DURATION_MIN
            if l_start <= latest_lunch_start + _EPS and l_dep <= end_limit + _EPS:
                current_steps.append(
                    SolverStep(
                        poi_id=VIRTUAL_LUNCH_ID,
                        arrival_min=l_start,
                        departure_min=l_dep,
                        travel_min=0.0,
                        distance_m=0.0,
                        travel_mode="walk",
                        transport_cost_usd=0.0,
                        interest=0.0,
                        is_lunch=True,
                    )
                )
                dfs(cur_idx, l_dep, used_mask, 0, total_i, total_cost, True)
                current_steps.pop()

        # Option B: visit an unvisited candidate POI
        for i in range(n):
            if used_mask & (1 << i):
                continue
            poi = pois[i]
            if exceeds_large_museum_streak(consec_large, poi):
                continue

            leg = legs[cur_idx][i]
            raw_arr = cur_t + leg.travel_min

            # Can this candidate serve as the lunch block?
            if lunch_required and not lunch_done and is_lunch_cand[i]:
                l_start = max(raw_arr, float(LUNCH_WINDOW_START_MIN))
                l_dur = max(durations[i], LUNCH_MIN_DURATION_MIN)
                l_dep = l_start + l_dur
                if l_start <= latest_lunch_start + _EPS and l_dep <= end_limit + _EPS:
                    ok_open, _, _ = is_open_for_visit(poi, weekday, month, int(round(l_start)))
                    if ok_open:
                        current_steps.append(
                            SolverStep(
                                poi_id=poi.id,
                                arrival_min=l_start,
                                departure_min=l_dep,
                                travel_min=leg.travel_min,
                                distance_m=leg.distance_m,
                                travel_mode=leg.travel_mode,
                                transport_cost_usd=leg.transport_cost_usd,
                                interest=interests[i],
                                is_lunch=True,
                            )
                        )
                        dfs(
                            i,
                            l_dep,
                            used_mask | (1 << i),
                            0,
                            total_i + interests[i],
                            total_cost + poi.price_usd + leg.transport_cost_usd,
                            True,
                        )
                        current_steps.pop()
                # If raw arrival is already near/after lunch, don't duplicate non-lunch branch
                if raw_arr >= LUNCH_WINDOW_START_MIN - _EPS:
                    continue

            dep = raw_arr + durations[i]
            if dep > end_limit + _EPS:
                continue
            if lunch_required and not lunch_done and dep > latest_lunch_start + _EPS:
                continue

            ok_open, _, _ = is_open_for_visit(poi, weekday, month, int(round(raw_arr)))
            if not ok_open:
                continue

            next_streak = consec_large + 1 if poi.is_large_museum else 0
            current_steps.append(
                SolverStep(
                    poi_id=poi.id,
                    arrival_min=raw_arr,
                    departure_min=dep,
                    travel_min=leg.travel_min,
                    distance_m=leg.distance_m,
                    travel_mode=leg.travel_mode,
                    transport_cost_usd=leg.transport_cost_usd,
                    interest=interests[i],
                    is_lunch=False,
                )
            )
            dfs(
                i,
                dep,
                used_mask | (1 << i),
                next_streak,
                total_i + interests[i],
                total_cost + poi.price_usd + leg.transport_cost_usd,
                lunch_done,
            )
            current_steps.pop()

    dfs(
        cur_idx=n,
        cur_t=float(start_min),
        used_mask=0,
        consec_large=0,
        total_i=0.0,
        total_cost=0.0,
        lunch_done=not lunch_required,
    )

    # Graceful fallback if mandatory lunch couldn't fit with a market (retry with virtual lunch)
    if best_interest < 0 and lunch_required and has_market_lunch:
        has_market_lunch = False
        dfs(n, float(start_min), 0, 0, 0.0, 0.0, False)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    if best_interest < 0:
        return SolverOutput(solve_time_ms=elapsed_ms, states_evaluated=states)

    return SolverOutput(
        steps=best_steps,
        total_interest=round(best_interest, 6),
        used_min=round(best_used, 2),
        lunch_scheduled=any(s.is_lunch for s in best_steps),
        solve_time_ms=elapsed_ms,
        states_evaluated=states,
    )
