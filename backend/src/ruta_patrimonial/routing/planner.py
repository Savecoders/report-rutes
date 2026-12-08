"""High-level ItineraryPlanner orchestrating filtering, OPTW solvers, and auditability."""

from __future__ import annotations

from pydantic import BaseModel, Field

from ruta_patrimonial.domain.constants import (
    MIN_INTEREST_THRESHOLD,
    PLAZA_GRANDE_ID,
)
from ruta_patrimonial.domain.models import (
    ExcludedCandidate,
    ItineraryResult,
    RouteSegment,
    ScheduledStop,
    SolverName,
    SolverSummary,
)
from ruta_patrimonial.routing.constraints import (
    check_static_schedule_eligibility,
    departure_warning_if_closing,
    format_hhmm,
    needs_lunch_block,
    parse_date_iso,
    parse_hhmm,
    passes_wheelchair_rule,
)
from ruta_patrimonial.routing.graph_service import GraphService
from ruta_patrimonial.routing.solvers import SolverItem, SolverOutput
from ruta_patrimonial.routing.solvers.branch_and_bound import solve_branch_and_bound
from ruta_patrimonial.routing.solvers.greedy import VIRTUAL_LUNCH_ID, solve_greedy
from ruta_patrimonial.routing.solvers.ortools_solver import solve_ortools

_SOLVER_LABELS: dict[SolverName, str] = {
    "greedy": "Heurística voraz (interés/min)",
    "branch_and_bound": "Exacto (Branch-and-Bound)",
    "ortools": "Google OR-Tools (AddDisjunction)",
}


class CandidateInput(BaseModel):
    poi_id: str
    interest: float = Field(ge=0.0, le=1.0)
    mandatory: bool = False


class PlanRequest(BaseModel):
    start_poi_id: str | None = PLAZA_GRANDE_ID
    start_name: str | None = None
    start_lat: float | None = None
    start_lon: float | None = None
    candidates: list[CandidateInput]
    start_time: str = "10:00"
    budget_min: int = Field(default=240, gt=0, le=720)
    date_iso: str = "2026-12-09"
    excluded_types: list[str] = Field(default_factory=list)
    must_include_ids: list[str] = Field(default_factory=list)
    previous_stop_ids: list[str] = Field(default_factory=list)
    wheelchair_mode: bool = False
    rain_mode: bool = False
    include_lunch: bool | None = None
    solver: SolverName = "branch_and_bound"


class ItineraryPlanner:
    """Runs deterministic pre-filtering, OPTW optimization, and geometry assembly."""

    def __init__(self, graph_service: GraphService) -> None:
        self.graph_service = graph_service

    def _resolve_start(self, req: PlanRequest) -> tuple[str, str, float, float, list[str]]:
        warnings: list[str] = []
        if req.start_poi_id:
            poi = self.graph_service.get_poi(req.start_poi_id)
            if poi is not None and self.graph_service.has_matrix_entry(poi.id):
                return poi.id, req.start_name or poi.name, poi.lat, poi.lon, warnings
        if req.start_lat is not None and req.start_lon is not None:
            anchor, dist_m = self.graph_service.nearest_in_bbox_poi(req.start_lat, req.start_lon)
            if dist_m > 300:
                warnings.append(
                    f"El punto de inicio está a {dist_m:.0f} m del atractivo más cercano "
                    f"({anchor.name}); se usa como ancla del grafo."
                )
            return anchor.id, req.start_name or anchor.name, req.start_lat, req.start_lon, warnings
        fallback = self.graph_service.get_poi(PLAZA_GRANDE_ID)
        assert fallback is not None
        warnings.append("Se usó Plaza Grande como punto de inicio por defecto.")
        return fallback.id, fallback.name, fallback.lat, fallback.lon, warnings

    def _prefilter(
        self,
        req: PlanRequest,
        start_id: str,
        weekday: int,
        month: int,
    ) -> tuple[list[SolverItem], list[ExcludedCandidate]]:
        excluded_types = {t.strip().lower() for t in req.excluded_types}
        must_set = set(req.must_include_ids)
        seen: set[str] = set()
        eligible: list[SolverItem] = []
        excluded: list[ExcludedCandidate] = []

        # Deduplicate keeping highest interest / mandatory flag
        merged: dict[str, CandidateInput] = {}
        for c in req.candidates:
            prev = merged.get(c.poi_id)
            if prev is None:
                merged[c.poi_id] = c.model_copy(
                    update={"mandatory": c.mandatory or (c.poi_id in must_set)}
                )
            else:
                merged[c.poi_id] = CandidateInput(
                    poi_id=c.poi_id,
                    interest=max(prev.interest, c.interest),
                    mandatory=prev.mandatory or c.mandatory or (c.poi_id in must_set),
                )

        # Ensure explicitly required POIs appear even if absent from req.candidates
        for mid in req.must_include_ids:
            if mid not in merged:
                merged[mid] = CandidateInput(poi_id=mid, interest=0.85, mandatory=True)

        for cand in merged.values():
            if cand.poi_id in seen:
                continue
            seen.add(cand.poi_id)

            poi = self.graph_service.get_poi(cand.poi_id)
            if poi is None:
                excluded.append(
                    ExcludedCandidate(
                        poi_id=cand.poi_id,
                        name=cand.poi_id,
                        interest=cand.interest,
                        reason_code="unknown_place",
                        reason_text="No existe en el catálogo oficial de atractivos.",
                    )
                )
                continue

            if poi.id == start_id and not cand.mandatory:
                continue

            if poi.duplicate_of:
                excluded.append(
                    ExcludedCandidate(
                        poi_id=poi.id,
                        name=poi.name,
                        interest=cand.interest,
                        reason_code="duplicate_record",
                        reason_text=f"Registro duplicado de {poi.duplicate_of}.",
                    )
                )
                continue

            if not poi.in_graph_bbox or not self.graph_service.has_matrix_entry(poi.id):
                excluded.append(
                    ExcludedCandidate(
                        poi_id=poi.id,
                        name=poi.name,
                        interest=cand.interest,
                        reason_code="outside_graph_bbox",
                        reason_text=(
                            f"Ubicado fuera del grafo peatonal de 1,8 km del Centro Histórico "
                            f"(parroquia {poi.parish})."
                        ),
                    )
                )
                continue

            if poi.poi_type.lower() in excluded_types and not cand.mandatory:
                excluded.append(
                    ExcludedCandidate(
                        poi_id=poi.id,
                        name=poi.name,
                        interest=cand.interest,
                        reason_code="user_excluded_category",
                        reason_text=f"Descartado por preferencia negativa del turista ({poi.poi_type}).",
                    )
                )
                continue

            if cand.interest < MIN_INTEREST_THRESHOLD and not cand.mandatory and not poi.is_lunch_spot:
                excluded.append(
                    ExcludedCandidate(
                        poi_id=poi.id,
                        name=poi.name,
                        interest=round(cand.interest, 3),
                        reason_code="below_interest_threshold",
                        reason_text=(
                            f"Similitud ({cand.interest:.2f}) menor al umbral mínimo de "
                            f"{MIN_INTEREST_THRESHOLD:.2f} (Guía §5)."
                        ),
                    )
                )
                continue

            if req.wheelchair_mode:
                w_ok, w_reason = passes_wheelchair_rule(poi)
                if not w_ok:
                    excluded.append(
                        ExcludedCandidate(
                            poi_id=poi.id,
                            name=poi.name,
                            interest=round(cand.interest, 3),
                            reason_code="wheelchair_restricted",
                            reason_text=w_reason or "No apto en modo silla de ruedas.",
                        )
                    )
                    continue

            if req.rain_mode and not poi.indoor and not cand.mandatory:
                excluded.append(
                    ExcludedCandidate(
                        poi_id=poi.id,
                        name=poi.name,
                        interest=round(cand.interest, 3),
                        reason_code="rain_outdoor_filtered",
                        reason_text="Atractivo al aire libre descartado por modo lluvia.",
                    )
                )
                continue

            open_ok, reason_code, reason_text = check_static_schedule_eligibility(
                poi, weekday, month
            )
            if not open_ok and reason_code is not None:
                excluded.append(
                    ExcludedCandidate(
                        poi_id=poi.id,
                        name=poi.name,
                        interest=round(cand.interest, 3),
                        reason_code=reason_code,
                        reason_text=reason_text or "Cerrado en la fecha solicitada.",
                    )
                )
                continue

            eligible.append(
                SolverItem(
                    poi=poi,
                    interest=round(cand.interest, 4),
                    mandatory=cand.mandatory,
                    is_lunch_candidate=poi.is_lunch_spot,
                )
            )

        return eligible, excluded

    def _run_solver(
        self,
        solver_name: SolverName,
        start_id: str,
        eligible: list[SolverItem],
        start_min: int,
        budget_min: int,
        weekday: int,
        month: int,
        wheelchair: bool,
        lunch_required: bool,
    ) -> SolverOutput:
        if solver_name == "greedy":
            return solve_greedy(
                self.graph_service,
                start_id,
                eligible,
                start_min,
                budget_min,
                weekday,
                month,
                wheelchair=wheelchair,
                lunch_required=lunch_required,
            )
        if solver_name == "ortools":
            return solve_ortools(
                self.graph_service,
                start_id,
                eligible,
                start_min,
                budget_min,
                weekday,
                month,
                wheelchair=wheelchair,
                lunch_required=lunch_required,
            )
        return solve_branch_and_bound(
            self.graph_service,
            start_id,
            eligible,
            start_min,
            budget_min,
            weekday,
            month,
            wheelchair=wheelchair,
            lunch_required=lunch_required,
        )

    def plan(self, req: PlanRequest) -> ItineraryResult:
        """Compute a single complete ItineraryResult with route segments and exclusions."""
        date_iso, weekday, month, weekday_name = parse_date_iso(req.date_iso)
        start_min = parse_hhmm(req.start_time)
        end_limit = start_min + req.budget_min
        lunch_required = (
            req.include_lunch
            if req.include_lunch is not None
            else needs_lunch_block(start_min, end_limit)
        )

        start_id, start_name, start_lat, start_lon, warnings = self._resolve_start(req)
        eligible, excluded = self._prefilter(req, start_id, weekday, month)

        out = self._run_solver(
            req.solver,
            start_id,
            eligible,
            start_min,
            req.budget_min,
            weekday,
            month,
            req.wheelchair_mode,
            lunch_required,
        )

        # Build ScheduledStop list and polyline segments
        stops: list[ScheduledStop] = []
        segments: list[RouteSegment] = []
        route_coords: list[list[float]] = []
        prev_poi_id = start_id
        total_entry = 0.0
        total_transport = 0.0
        total_walk_m = 0.0
        chosen_ids: set[str] = set()

        for order, step in enumerate(out.steps, start=1):
            if step.poi_id == VIRTUAL_LUNCH_ID:
                anchor = self.graph_service.get_poi(prev_poi_id)
                assert anchor is not None
                stops.append(
                    ScheduledStop(
                        order=order,
                        poi_id=VIRTUAL_LUNCH_ID,
                        name="Pausa de almuerzo (mercado o restaurante)",
                        poi_type="mercado",
                        lat=anchor.lat,
                        lon=anchor.lon,
                        arrival_time=format_hhmm(step.arrival_min),
                        departure_time=format_hhmm(step.departure_min),
                        arrival_min=int(round(step.arrival_min)),
                        departure_min=int(round(step.departure_min)),
                        travel_mode="walk",
                        travel_min=0.0,
                        travel_distance_m=0.0,
                        visit_min=int(round(step.departure_min - step.arrival_min)),
                        interest=0.0,
                        entry_cost_usd=0.0,
                        is_lunch=True,
                        notes=["Franja obligatoria de almuerzo 13:00–14:30 (Guía §6)."],
                    )
                )
                continue

            poi = self.graph_service.get_poi(step.poi_id)
            assert poi is not None
            chosen_ids.add(poi.id)

            notes: list[str] = []
            if step.is_lunch:
                notes.append("Almuerzo típico incluido en el tiempo (45 min, Guía §3 y §6).")
            if step.travel_mode == "taxi":
                notes.append("Tramo con taxi El Panecillo ↔ Plaza de Santo Domingo (USD 3,00/trayecto, Guía §7).")
            if poi.duration_source == "default_tier":
                notes.append("Duración/tarifa estimada por tier por defecto (no explícita en Guía §3).")
            close_warn = departure_warning_if_closing(
                poi, weekday, int(round(step.arrival_min)), int(round(step.departure_min))
            )
            if close_warn:
                notes.append(close_warn)

            segs = self.graph_service.build_segments(
                prev_poi_id, poi.id, wheelchair=req.wheelchair_mode
            )
            segments.extend(segs)
            for seg in segs:
                if seg.travel_mode == "walk":
                    total_walk_m += seg.distance_m
                for c in seg.coords:
                    if not route_coords or route_coords[-1] != c:
                        route_coords.append(c)

            stops.append(
                ScheduledStop(
                    order=order,
                    poi_id=poi.id,
                    name=poi.name,
                    poi_type=poi.poi_type,
                    lat=poi.lat,
                    lon=poi.lon,
                    arrival_time=format_hhmm(step.arrival_min),
                    departure_time=format_hhmm(step.departure_min),
                    arrival_min=int(round(step.arrival_min)),
                    departure_min=int(round(step.departure_min)),
                    travel_mode="taxi" if step.travel_mode == "taxi" else "walk",
                    travel_min=round(step.travel_min, 1),
                    travel_distance_m=round(step.distance_m, 1),
                    visit_min=int(round(step.departure_min - step.arrival_min)),
                    interest=round(step.interest, 3),
                    entry_cost_usd=round(poi.price_usd, 2),
                    transport_cost_usd=round(step.transport_cost_usd, 2),
                    is_lunch=step.is_lunch,
                    is_large_museum=poi.is_large_museum,
                    notes=notes,
                )
            )
            total_entry += poi.price_usd
            total_transport += step.transport_cost_usd
            prev_poi_id = poi.id

        # Record eligible candidates that were not selected by the solver
        for it in sorted(eligible, key=lambda x: x.interest):
            if it.poi.id in chosen_ids:
                continue
            was_prev = it.poi.id in req.previous_stop_ids
            excluded.append(
                ExcludedCandidate(
                    poi_id=it.poi.id,
                    name=it.poi.name,
                    interest=round(it.interest, 3),
                    reason_code="lower_priority_trimmed" if was_prev else "time_budget_exceeded",
                    reason_text=(
                        f"Retirado para dar cabida a las paradas prioritarias "
                        f"(menor interés: {it.interest:.2f}, {it.poi.duration_min} min)."
                        if was_prev
                        else (
                            f"No entra en el presupuesto de {req.budget_min} min o en la combinación "
                            f"de máximo interés ({it.poi.duration_min} min, horario {it.poi.schedule.raw_text})."
                        )
                    ),
                )
            )

        # Track stops removed relative to a previous itinerary turn (e.g. adding plaque photo)
        replaced_stops: list[str] = []
        for pid in req.previous_stop_ids:
            if pid not in chosen_ids and pid != VIRTUAL_LUNCH_ID:
                old_poi = self.graph_service.get_poi(pid)
                replaced_stops.append(old_poi.name if old_poi else pid)

        if lunch_required and not out.lunch_scheduled:
            warnings.append(
                "No fue posible encajar los 45 min de almuerzo (13:00–14:30) con las restricciones dadas."
            )
        if req.wheelchair_mode:
            warnings.append(
                "Modo silla de ruedas activo: se excluyeron escaleras (710 aristas), La Ronda y subidas a San Juan (Rec §6)."
            )
        if req.rain_mode:
            warnings.append("Modo lluvia activo: se priorizaron atractivos bajo techo.")

        end_time_str = stops[-1].departure_time if stops else req.start_time

        return ItineraryResult(
            solver=req.solver,
            solve_time_ms=out.solve_time_ms,
            states_evaluated=out.states_evaluated,
            date_iso=date_iso,
            weekday=weekday,
            weekday_name=weekday_name,
            start_id=start_id,
            start_name=start_name,
            start_lat=start_lat,
            start_lon=start_lon,
            start_time=format_hhmm(start_min),
            end_time=end_time_str,
            budget_min=req.budget_min,
            used_min=round(out.used_min, 1),
            total_walk_distance_m=round(total_walk_m, 1),
            total_interest=round(out.total_interest, 4),
            entry_cost_usd_per_person=round(total_entry, 2),
            transport_cost_usd=round(total_transport, 2),
            lunch_scheduled=out.lunch_scheduled,
            wheelchair_mode=req.wheelchair_mode,
            rain_mode=req.rain_mode,
            stops=stops,
            excluded=excluded,
            segments=segments,
            route_coords=route_coords,
            replaced_stops=replaced_stops,
            warnings=warnings,
        )

    def compare_solvers(self, req: PlanRequest) -> list[SolverSummary]:
        """Run Greedy, exact Branch-and-Bound, and OR-Tools on the identical request."""
        results: list[ItineraryResult] = [
            self.plan(req.model_copy(update={"solver": name}))
            for name in ("greedy", "branch_and_bound", "ortools")
        ]
        exact_interest = next(
            r.total_interest for r in results if r.solver == "branch_and_bound"
        )
        best_ref = max(exact_interest, max((r.total_interest for r in results), default=0.0))

        summaries: list[SolverSummary] = []
        for r in results:
            gap = (
                0.0
                if best_ref <= 1e-9
                else round(max(0.0, (best_ref - r.total_interest) / best_ref) * 100.0, 2)
            )
            summaries.append(
                SolverSummary(
                    solver=r.solver,
                    label=_SOLVER_LABELS[r.solver],
                    total_interest=r.total_interest,
                    stop_count=len(r.stops),
                    stop_ids=[s.poi_id for s in r.stops],
                    stop_names=[s.name for s in r.stops],
                    used_min=r.used_min,
                    entry_cost_usd_per_person=r.entry_cost_usd_per_person,
                    transport_cost_usd=r.transport_cost_usd,
                    solve_time_ms=r.solve_time_ms,
                    states_evaluated=r.states_evaluated,
                    optimality_gap_pct=gap,
                )
            )
        return summaries
