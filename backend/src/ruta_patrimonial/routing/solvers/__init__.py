"""OPTW solver implementations: Greedy, exact Branch-and-Bound, and OR-Tools."""

from __future__ import annotations

from dataclasses import dataclass, field

from ruta_patrimonial.domain.models import PoiRecord


@dataclass(frozen=True, slots=True)
class SolverItem:
    poi: PoiRecord
    interest: float
    mandatory: bool = False
    is_lunch_candidate: bool = False


@dataclass(slots=True)
class SolverStep:
    poi_id: str  # "LUNCH-BREAK" for virtual lunch block when no market candidate exists
    arrival_min: float
    departure_min: float
    travel_min: float
    distance_m: float
    travel_mode: str  # "walk" | "taxi"
    transport_cost_usd: float
    interest: float
    is_lunch: bool = False


@dataclass(slots=True)
class SolverOutput:
    steps: list[SolverStep] = field(default_factory=list)
    total_interest: float = 0.0
    used_min: float = 0.0
    lunch_scheduled: bool = False
    solve_time_ms: float = 0.0
    states_evaluated: int = 0
