"""Google OR-Tools OPTW solver using AddDisjunction penalties for triple comparison."""

from __future__ import annotations

import time

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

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
from ruta_patrimonial.routing.solvers.greedy import VIRTUAL_LUNCH_ID

_SCALE = 10_000  # Integer scaling factor for interest penalties
_TIME_SCALE = 10  # Tenths of a minute for integer OR-Tools transit callbacks


def _node_time_window(
    item: SolverItem,
    weekday: int,
    start_min: int,
    end_min: int,
    is_dedicated_lunch: bool,
) -> tuple[int, int]:
    """Return earliest and latest feasible arrival minute (single outer window for OR-Tools)."""
    if is_dedicated_lunch:
        lo = max(start_min, LUNCH_WINDOW_START_MIN)
        hi = min(end_min, LUNCH_WINDOW_END_MIN) - max(item.poi.duration_min, LUNCH_MIN_DURATION_MIN)
        return lo, max(lo, hi)

    sched = item.poi.schedule
    if sched.mode == "always_open":
        return start_min, max(start_min, end_min - item.poi.duration_min)

    intervals = sched.by_weekday.get(weekday, [])
    if not intervals:
        return start_min, start_min - 1

    earliest = min(iv.open_min for iv in intervals)
    latest_entry = max(
        (iv.last_entry_min if iv.last_entry_min is not None else iv.close_min - 1)
        for iv in intervals
    )
    lo = max(start_min, earliest)
    hi = min(end_min - item.poi.duration_min, latest_entry)
    return lo, hi


def solve_ortools(
    graph_service: GraphService,
    start_id: str,
    items: list[SolverItem],
    start_min: int,
    budget_min: int,
    weekday: int,
    month: int,
    wheelchair: bool = False,
    lunch_required: bool = False,
    time_limit_seconds: float = 1.5,
) -> SolverOutput:
    """Solve OPTW open-path itinerary via OR-Tools RoutingModel + AddDisjunction."""
    t0 = time.perf_counter()
    if not items and not lunch_required:
        return SolverOutput(solve_time_ms=0.0, states_evaluated=0)

    end_min = start_min + budget_min
    lunch_idx: int | None = None
    use_virtual_lunch = False

    if lunch_required:
        market_indices = [i for i, it in enumerate(items) if it.is_lunch_candidate]
        if market_indices:
            lunch_idx = max(market_indices, key=lambda i: items[i].interest)
        else:
            use_virtual_lunch = True

    # Node layout: 0 = start depot, 1..m = items (+ optional virtual lunch), last = dummy end node
    n_items = len(items)
    virtual_lunch_node = n_items + 1 if use_virtual_lunch else None
    end_node = n_items + (2 if use_virtual_lunch else 1)
    num_nodes = end_node + 1

    manager = pywrapcp.RoutingIndexManager(num_nodes, 1, [0], [end_node])
    routing = pywrapcp.RoutingModel(manager)

    def node_poi_id(node: int) -> str | None:
        if node == 0:
            return start_id
        if 1 <= node <= n_items:
            return items[node - 1].poi.id
        return None

    def service_min(node: int) -> int:
        if 1 <= node <= n_items:
            dur = items[node - 1].poi.duration_min
            if lunch_idx is not None and node - 1 == lunch_idx:
                return max(dur, LUNCH_MIN_DURATION_MIN)
            return dur
        if virtual_lunch_node is not None and node == virtual_lunch_node:
            return LUNCH_MIN_DURATION_MIN
        return 0

    def transit_cb(from_index: int, to_index: int) -> int:
        u = manager.IndexToNode(from_index)
        v = manager.IndexToNode(to_index)
        if u == v or end_node in (u, v):
            return service_min(u) * _TIME_SCALE
        if virtual_lunch_node is not None and (u == virtual_lunch_node or v == virtual_lunch_node):
            return service_min(u) * _TIME_SCALE
        pid_u = node_poi_id(u)
        pid_v = node_poi_id(v)
        assert pid_u is not None and pid_v is not None
        leg = graph_service.travel_between(pid_u, pid_v, wheelchair=wheelchair)
        return int(round((service_min(u) + leg.travel_min) * _TIME_SCALE))

    def arc_cost_cb(from_index: int, to_index: int) -> int:
        # Tiny tie-breaker cost on travel time so skipping penalties dominate strictly
        u = manager.IndexToNode(from_index)
        v = manager.IndexToNode(to_index)
        if u == v or end_node in (u, v):
            return 0
        if virtual_lunch_node is not None and (u == virtual_lunch_node or v == virtual_lunch_node):
            return 0
        pid_u = node_poi_id(u)
        pid_v = node_poi_id(v)
        assert pid_u is not None and pid_v is not None
        leg = graph_service.travel_between(pid_u, pid_v, wheelchair=wheelchair)
        return int(round(leg.travel_min))

    transit_idx = routing.RegisterTransitCallback(transit_cb)
    cost_idx = routing.RegisterTransitCallback(arc_cost_cb)
    routing.SetArcCostEvaluatorOfAllVehicles(cost_idx)

    routing.AddDimension(
        transit_idx,
        budget_min * _TIME_SCALE,  # allow waiting (e.g., until 13:00 lunch)
        end_min * _TIME_SCALE,
        False,
        "Time",
    )
    time_dim = routing.GetDimensionOrDie("Time")
    time_dim.CumulVar(routing.Start(0)).SetRange(start_min * _TIME_SCALE, start_min * _TIME_SCALE)
    time_dim.CumulVar(routing.End(0)).SetRange(start_min * _TIME_SCALE, end_min * _TIME_SCALE)

    # Set time windows & disjunctions (skip penalty = interest * _SCALE)
    for i, it in enumerate(items):
        node = i + 1
        r_idx = manager.NodeToIndex(node)
        is_lunch = lunch_idx is not None and i == lunch_idx
        lo, hi = _node_time_window(it, weekday, start_min, end_min, is_lunch)
        if hi < lo:
            # Infeasible node: keep droppable with 0 penalty and impossible mandatory status
            time_dim.CumulVar(r_idx).SetRange(start_min * _TIME_SCALE, end_min * _TIME_SCALE)
            routing.AddDisjunction([r_idx], 0)
            routing.solver().Add(routing.ActiveVar(r_idx) == 0)
            continue

        time_dim.CumulVar(r_idx).SetRange(lo * _TIME_SCALE, hi * _TIME_SCALE)
        if it.mandatory or is_lunch:
            # High penalty keeps solver feasible even on over-constrained inputs
            routing.AddDisjunction([r_idx], int(_SCALE * 100 + it.interest * _SCALE))
        else:
            routing.AddDisjunction([r_idx], max(1, int(round(it.interest * _SCALE))))

    if virtual_lunch_node is not None:
        vl_idx = manager.NodeToIndex(virtual_lunch_node)
        lo = max(start_min, LUNCH_WINDOW_START_MIN)
        hi = max(lo, min(end_min, LUNCH_WINDOW_END_MIN) - LUNCH_MIN_DURATION_MIN)
        time_dim.CumulVar(vl_idx).SetRange(lo * _TIME_SCALE, hi * _TIME_SCALE)
        routing.AddDisjunction([vl_idx], int(_SCALE * 100))

    # Enforce max 2 consecutive large museums via a resetting counter dimension (or CP constraint)
    solver = routing.solver()
    large_nodes = {i + 1 for i, it in enumerate(items) if it.poi.is_large_museum}
    for n1 in large_nodes:
        idx1 = manager.NodeToIndex(n1)
        next1 = routing.NextVar(idx1)
        for n2 in large_nodes:
            if n2 == n1:
                continue
            idx2 = manager.NodeToIndex(n2)
            next2 = routing.NextVar(idx2)
            for n3 in large_nodes:
                if n3 in (n1, n2):
                    continue
                idx3 = manager.NodeToIndex(n3)
                solver.Add((next1 == idx2) + (next2 == idx3) <= 1)

    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    params.local_search_metaheuristic = (
        routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    )
    params.time_limit.FromMilliseconds(max(200, int(time_limit_seconds * 1000)))

    solution = routing.SolveWithParameters(params)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    if solution is None:
        return SolverOutput(solve_time_ms=elapsed_ms, states_evaluated=int(solver.Branches()))

    # Reconstruct validated steps (also guarding exact midday split schedules)
    steps: list[SolverStep] = []
    cur_poi_id = start_id
    cur_t = float(start_min)
    consec_large = 0

    index = solution.Value(routing.NextVar(routing.Start(0)))
    while not routing.IsEnd(index):
        node = manager.IndexToNode(index)
        if virtual_lunch_node is not None and node == virtual_lunch_node:
            l_start = max(cur_t, float(LUNCH_WINDOW_START_MIN))
            l_dep = l_start + LUNCH_MIN_DURATION_MIN
            if l_dep <= end_min + 1e-6:
                steps.append(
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
                cur_t = l_dep
                consec_large = 0
        elif 1 <= node <= n_items:
            it = items[node - 1]
            is_lunch = lunch_idx is not None and (node - 1) == lunch_idx
            leg = graph_service.travel_between(cur_poi_id, it.poi.id, wheelchair=wheelchair)
            raw_arr = cur_t + leg.travel_min
            arr = max(raw_arr, float(LUNCH_WINDOW_START_MIN)) if is_lunch else raw_arr
            dur = max(it.poi.duration_min, LUNCH_MIN_DURATION_MIN) if is_lunch else it.poi.duration_min
            dep = arr + dur
            ok_open, _, _ = is_open_for_visit(it.poi, weekday, month, int(round(arr)))
            if ok_open and dep <= end_min + 1e-6 and not exceeds_large_museum_streak(consec_large, it.poi):
                steps.append(
                    SolverStep(
                        poi_id=it.poi.id,
                        arrival_min=arr,
                        departure_min=dep,
                        travel_min=leg.travel_min,
                        distance_m=leg.distance_m,
                        travel_mode=leg.travel_mode,
                        transport_cost_usd=leg.transport_cost_usd,
                        interest=it.interest,
                        is_lunch=is_lunch,
                    )
                )
                cur_poi_id = it.poi.id
                cur_t = dep
                consec_large = 0 if is_lunch else (consec_large + 1 if it.poi.is_large_museum else 0)

        index = solution.Value(routing.NextVar(index))

    return SolverOutput(
        steps=steps,
        total_interest=round(sum(s.interest for s in steps), 6),
        used_min=round(max(0.0, cur_t - start_min), 2) if steps else 0.0,
        lunch_scheduled=any(s.is_lunch for s in steps),
        solve_time_ms=elapsed_ms,
        states_evaluated=max(1, int(solver.Branches())),
    )
