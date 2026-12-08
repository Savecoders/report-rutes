"""Tests for OPTW routing solvers (Greedy, exact Branch-and-Bound, OR-Tools) and maps."""

from __future__ import annotations

from itertools import permutations
from pathlib import Path

import pytest

from ruta_patrimonial.config import get_settings
from ruta_patrimonial.maps.folium_builder import build_folium_html
from ruta_patrimonial.maps.geojson_builder import build_itinerary_geojson
from ruta_patrimonial.routing.constraints import is_open_for_visit, parse_hhmm
from ruta_patrimonial.routing.graph_service import GraphService
from ruta_patrimonial.routing.planner import CandidateInput, ItineraryPlanner, PlanRequest


@pytest.fixture(scope="module")
def planner() -> ItineraryPlanner:
    settings = get_settings()
    gs = GraphService.from_derived(
        catalog_path=settings.derived_dir / "catalog_enriched.json",
        matrices_path=settings.derived_dir / "matrices_48x48.npz",
        graph_path=None,  # fast matrix-only mode for unit tests
    )
    return ItineraryPlanner(gs)


def _unpruned_brute_force_best(
    gs: GraphService,
    start_id: str,
    cands: list[tuple[str, float]],
    start_min: int,
    budget_min: int,
    weekday: int,
    month: int,
) -> float:
    """Reference unpruned brute-force solver for small N (no lunch overlap window)."""
    end_limit = start_min + budget_min
    best = 0.0
    for r in range(1, len(cands) + 1):
        for seq in permutations(cands, r):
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
            if ok and total_i > best:
                best = total_i
    return round(best, 6)


def test_branch_and_bound_matches_unpruned_brute_force(planner: ItineraryPlanner) -> None:
    # Wednesday 09:00 for 150 min (09:00-11:30, outside lunch window) on 6 real POIs
    cands = [
        ("ATR-085", 0.88),  # Compañía 30 min
        ("ATR-094", 0.82),  # San Francisco 30 min
        ("ATR-091", 0.79),  # Catedral 30 min
        ("ATR-009", 0.91),  # Mena Caamaño 75 min (large)
        ("ATR-011", 0.76),  # Arte Colonial 40 min
        ("ATR-083", 0.65),  # El Sagrario 30 min
    ]
    req = PlanRequest(
        start_poi_id="ATR-148",
        candidates=[CandidateInput(poi_id=pid, interest=s) for pid, s in cands],
        start_time="09:00",
        budget_min=150,
        date_iso="2026-12-09",  # Wednesday
        solver="branch_and_bound",
    )
    res = planner.plan(req)
    exact_ref = _unpruned_brute_force_best(
        planner.graph_service,
        "ATR-148",
        cands,
        parse_hhmm("09:00"),
        150,
        weekday=2,
        month=12,
    )
    assert res.total_interest == pytest.approx(exact_ref, abs=1e-4)
    assert res.used_min <= 150.0 + 1e-4


def test_wednesday_video_scenario_schedules_lunch_and_excludes_low_score_and_theaters(
    planner: ItineraryPlanner,
) -> None:
    req = PlanRequest(
        start_poi_id="ATR-148",
        candidates=[
            CandidateInput(poi_id="ATR-094", interest=0.86),
            CandidateInput(poi_id="ATR-091", interest=0.83),
            CandidateInput(poi_id="ATR-018", interest=0.80),
            CandidateInput(poi_id="ATR-011", interest=0.77),
            CandidateInput(poi_id="ATR-024", interest=0.72),
            CandidateInput(poi_id="ATR-130", interest=0.78),  # Mercado Central
            CandidateInput(poi_id="ATR-037", interest=0.75),  # Teatro Bolívar (excluded)
            CandidateInput(poi_id="ATR-083", interest=0.28),  # Below 0.35 threshold
            CandidateInput(poi_id="ATR-098", interest=0.70),  # mass_only
            CandidateInput(poi_id="ATR-195", interest=0.90),  # outside graph BBox (74.9 km)
        ],
        start_time="10:00",
        budget_min=240,
        date_iso="2026-12-09",  # Wednesday
        excluded_types=["teatro"],
        solver="branch_and_bound",
    )
    res = planner.plan(req)
    assert res.lunch_scheduled is True
    lunch_stops = [s for s in res.stops if s.is_lunch]
    assert len(lunch_stops) == 1
    assert lunch_stops[0].poi_id == "ATR-130"
    assert 13 * 60 <= lunch_stops[0].arrival_min <= 14 * 60 + 30
    assert lunch_stops[0].visit_min >= 45
    assert res.used_min <= 240.0 + 1e-4

    excluded_map = {e.poi_id: e.reason_code for e in res.excluded}
    assert excluded_map["ATR-037"] == "user_excluded_category"
    assert excluded_map["ATR-083"] == "below_interest_threshold"
    assert excluded_map["ATR-098"] == "mass_only"
    assert excluded_map["ATR-195"] == "outside_graph_bbox"


def test_monday_closes_museums_and_changes_itinerary(planner: ItineraryPlanner) -> None:
    cands = [
        CandidateInput(poi_id="ATR-004", interest=0.92),  # closed Mon/Tue
        CandidateInput(poi_id="ATR-018", interest=0.90),  # closed Mon/Tue
        CandidateInput(poi_id="ATR-009", interest=0.88),  # closed Mon
        CandidateInput(poi_id="ATR-085", interest=0.81),  # open Mon
        CandidateInput(poi_id="ATR-094", interest=0.80),  # open Mon
        CandidateInput(poi_id="ATR-091", interest=0.78),  # open Mon
    ]
    wed = planner.plan(
        PlanRequest(start_poi_id="ATR-148", candidates=cands, start_time="09:30", budget_min=180, date_iso="2026-12-09")
    )
    mon = planner.plan(
        PlanRequest(start_poi_id="ATR-148", candidates=cands, start_time="09:30", budget_min=180, date_iso="2026-12-07")
    )
    mon_ids = {s.poi_id for s in mon.stops}
    assert "ATR-004" not in mon_ids
    assert "ATR-018" not in mon_ids
    assert "ATR-009" not in mon_ids
    assert [s.poi_id for s in wed.stops] != [s.poi_id for s in mon.stops]


def test_never_schedules_more_than_two_consecutive_large_museums(planner: ItineraryPlanner) -> None:
    req = PlanRequest(
        start_poi_id="ATR-148",
        candidates=[
            CandidateInput(poi_id="ATR-004", interest=0.95),  # large
            CandidateInput(poi_id="ATR-018", interest=0.94),  # large
            CandidateInput(poi_id="ATR-009", interest=0.93),  # large
            CandidateInput(poi_id="ATR-211", interest=0.92),  # large
            CandidateInput(poi_id="ATR-085", interest=0.50),  # church separator
        ],
        start_time="09:00",
        budget_min=230,  # 09:00-12:50 (no lunch)
        date_iso="2026-12-09",
        solver="branch_and_bound",
    )
    res = planner.plan(req)
    streak = 0
    for s in res.stops:
        streak = streak + 1 if s.is_large_museum else 0
        assert streak <= 2


def test_panecillo_uses_taxi_and_separates_transport_cost(planner: ItineraryPlanner) -> None:
    # Last stop -> one-way $3.00 taxi; continuing in CH -> roundtrip $6.00
    res_last = planner.plan(
        PlanRequest(
            start_poi_id="ATR-150",  # Plaza de Santo Domingo
            candidates=[CandidateInput(poi_id="ATR-008", interest=0.95)],
            start_time="10:00",
            budget_min=90,
            date_iso="2026-12-09",
            must_include_ids=["ATR-008"],
        )
    )
    assert len(res_last.stops) == 1
    assert res_last.stops[0].travel_mode == "taxi"
    assert res_last.stops[0].travel_min == pytest.approx(10.0)
    assert res_last.transport_cost_usd == pytest.approx(3.0)
    assert res_last.entry_cost_usd_per_person == pytest.approx(0.0)


def test_wheelchair_and_rain_modes_filter_correctly(planner: ItineraryPlanner) -> None:
    cands = [
        CandidateInput(poi_id="ATR-031", interest=0.90),  # Yaku (San Juan slope)
        CandidateInput(poi_id="ATR-006", interest=0.88),  # CAC (San Juan slope)
        CandidateInput(poi_id="ATR-150", interest=0.80),  # Plaza (outdoor)
        CandidateInput(poi_id="ATR-091", interest=0.82),  # Catedral (indoor, wheelchair ok)
        CandidateInput(poi_id="ATR-004", interest=0.85),  # Metropolitano (indoor, wheelchair ok)
    ]
    res = planner.plan(
        PlanRequest(
            start_poi_id="ATR-148",
            candidates=cands,
            start_time="10:00",
            budget_min=150,
            date_iso="2026-12-09",
            wheelchair_mode=True,
            rain_mode=True,
        )
    )
    excluded_map = {e.poi_id: e.reason_code for e in res.excluded}
    assert excluded_map["ATR-031"] == "wheelchair_restricted"
    assert excluded_map["ATR-006"] == "wheelchair_restricted"
    assert excluded_map["ATR-150"] == "rain_outdoor_filtered"
    assert all(s.poi_id in {"ATR-091", "ATR-004"} for s in res.stops)


def test_must_include_compania_replaces_lower_interest_stop(planner: ItineraryPlanner) -> None:
    base_cands = [
        CandidateInput(poi_id="ATR-094", interest=0.85),  # 30m
        CandidateInput(poi_id="ATR-091", interest=0.80),  # 30m
        CandidateInput(poi_id="ATR-011", interest=0.60),  # 40m lowest
    ]
    first = planner.plan(
        PlanRequest(start_poi_id="ATR-148", candidates=base_cands, start_time="10:00", budget_min=120, date_iso="2026-12-09")
    )
    prev_ids = [s.poi_id for s in first.stops]
    assert "ATR-011" in prev_ids

    updated = planner.plan(
        PlanRequest(
            start_poi_id="ATR-148",
            candidates=[*base_cands, CandidateInput(poi_id="ATR-085", interest=0.90)],
            start_time="10:00",
            budget_min=120,
            date_iso="2026-12-09",
            must_include_ids=["ATR-085"],
            previous_stop_ids=prev_ids,
        )
    )
    assert "ATR-085" in [s.poi_id for s in updated.stops]
    assert "Museo de Arte Colonial" in updated.replaced_stops


def test_compare_solvers_runs_greedy_bnb_and_ortools(planner: ItineraryPlanner) -> None:
    req = PlanRequest(
        start_poi_id="ATR-148",
        candidates=[
            CandidateInput(poi_id="ATR-085", interest=0.89),
            CandidateInput(poi_id="ATR-094", interest=0.84),
            CandidateInput(poi_id="ATR-091", interest=0.82),
            CandidateInput(poi_id="ATR-011", interest=0.78),
            CandidateInput(poi_id="ATR-015", interest=0.75),
            CandidateInput(poi_id="ATR-018", interest=0.88),
            CandidateInput(poi_id="ATR-130", interest=0.79),
            CandidateInput(poi_id="ATR-024", interest=0.71),
        ],
        start_time="10:00",
        budget_min=240,
        date_iso="2026-12-09",
    )
    summaries = planner.compare_solvers(req)
    by_name = {s.solver: s for s in summaries}
    assert set(by_name.keys()) == {"greedy", "branch_and_bound", "ortools"}
    assert by_name["branch_and_bound"].total_interest >= by_name["greedy"].total_interest - 1e-4
    assert by_name["branch_and_bound"].optimality_gap_pct == 0.0


def test_geojson_and_folium_builders_generate_valid_outputs(
    planner: ItineraryPlanner,
    tmp_path: Path,
) -> None:
    res = planner.plan(
        PlanRequest(
            start_poi_id="ATR-148",
            candidates=[
                CandidateInput(poi_id="ATR-085", interest=0.91),
                CandidateInput(poi_id="ATR-094", interest=0.84),
            ],
            start_time="10:00",
            budget_min=120,
            date_iso="2026-12-09",
        )
    )
    geojson = build_itinerary_geojson(res)
    assert geojson["type"] == "FeatureCollection"
    types = [f["geometry"]["type"] for f in geojson["features"]]
    assert "Point" in types and "LineString" in types

    out_html = tmp_path / "map.html"
    html = build_folium_html(res, output_path=out_html, api_base_url="/api")
    assert out_html.exists()
    assert "leaflet" in html.lower()
    assert "https://www.google.com/maps?q=" in html
    assert "/api/pois/ATR-085" in html
    assert res.stops[0].arrival_time in html
