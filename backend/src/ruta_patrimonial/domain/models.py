"""Pydantic v2 domain models shared across ingestion, routing, maps, agents, and API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

PoiType = Literal[
    "iglesia_convento",
    "museo_pequeno",
    "museo_grande",
    "plaza",
    "mercado",
    "basilica",
    "monumento",
    "centro_cultural",
    "teatro",
    "otro",
]

ScheduleMode = Literal[
    "fixed",
    "always_open",
    "by_event",
    "december_reservation",
    "mass_only",
    "parish_office",
    "missing",
]

ExclusionReasonCode = Literal[
    "below_interest_threshold",
    "user_excluded_category",
    "outside_graph_bbox",
    "closed_at_arrival",
    "past_last_entry",
    "mass_only",
    "reservation_required",
    "by_event_only",
    "wheelchair_restricted",
    "rain_outdoor_filtered",
    "max_large_museums",
    "time_budget_exceeded",
    "lower_priority_trimmed",
    "duplicate_record",
    "unknown_place",
]

SolverName = Literal["greedy", "branch_and_bound", "ortools"]


class TimeInterval(BaseModel):
    """Single open interval within a weekday in minutes from 00:00."""

    open_min: int = Field(ge=0, le=1440)
    close_min: int = Field(ge=0, le=1440)
    last_entry_min: int | None = Field(default=None, ge=0, le=1440)


class ScheduleSpec(BaseModel):
    """Normalized weekly opening schedule parsed from free-text ficha strings."""

    mode: ScheduleMode
    by_weekday: dict[int, list[TimeInterval]] = Field(default_factory=dict)
    reservation_weekdays: list[int] = Field(default_factory=list)
    raw_text: str = ""
    parse_source: Literal["deterministic", "llm_few_shot", "manual_verified"] = "deterministic"
    notes: str | None = None


class PoiRecord(BaseModel):
    """Enriched point of interest combining Geoportal ficha and derived rules."""

    id: str
    name: str
    category_raw: str
    poi_type: PoiType = "otro"
    parish: str
    description: str
    description_truncated: bool = False
    address: str | None = None
    schedule: ScheduleSpec
    pets_allowed: bool | None = None
    lat: float
    lon: float
    in_graph_bbox: bool = False
    in_historic_center: bool = False
    nearest_node_id: int | None = None
    snap_distance_m: float | None = None
    wheelchair_node_id: int | None = None
    wheelchair_reachable: bool = True
    duration_min: int = 30
    duration_source: Literal["guide_exact", "default_tier"] = "default_tier"
    is_large_museum: bool = False
    is_lunch_spot: bool = False
    price_usd: float = 0.0
    price_source: Literal["guide_exact", "default_tier", "unlisted"] = "unlisted"
    price_note: str | None = None
    indoor: bool = True
    slope_zone: bool = False
    wheelchair_recommended: bool = False
    duplicate_of: str | None = None
    aliases: list[str] = Field(default_factory=list)


class KbChunk(BaseModel):
    """Single numbered section chunk from base_conocimiento/*.txt."""

    chunk_id: str
    source_file: str
    document_title: str
    section_number: int
    section_title: str
    citation: str
    content: str


class ExcludedCandidate(BaseModel):
    """Candidate POI omitted from an itinerary together with a clear reason."""

    poi_id: str
    name: str
    interest: float
    reason_code: ExclusionReasonCode
    reason_text: str


class ScheduledStop(BaseModel):
    """Single ordered visit in a planned walking itinerary."""

    order: int
    poi_id: str
    name: str
    poi_type: str
    lat: float
    lon: float
    arrival_time: str
    departure_time: str
    arrival_min: int
    departure_min: int
    travel_mode: Literal["walk", "taxi"]
    travel_min: float
    travel_distance_m: float
    visit_min: int
    interest: float
    entry_cost_usd: float
    transport_cost_usd: float = 0.0
    is_lunch: bool = False
    is_large_museum: bool = False
    notes: list[str] = Field(default_factory=list)


class RouteSegment(BaseModel):
    """Polyline geometry for one consecutive leg between stops."""

    from_name: str
    to_name: str
    travel_mode: Literal["walk", "taxi"]
    distance_m: float
    travel_min: float
    coords: list[list[float]] = Field(default_factory=list)


class ItineraryResult(BaseModel):
    """Complete deterministic itinerary solution with auditability fields."""

    solver: SolverName
    solve_time_ms: float
    states_evaluated: int
    date_iso: str
    weekday: int
    weekday_name: str
    start_id: str | None = None
    start_name: str
    start_lat: float
    start_lon: float
    start_time: str
    end_time: str
    budget_min: int
    used_min: float
    total_walk_distance_m: float
    total_interest: float
    entry_cost_usd_per_person: float
    transport_cost_usd: float
    lunch_scheduled: bool
    wheelchair_mode: bool = False
    rain_mode: bool = False
    stops: list[ScheduledStop] = Field(default_factory=list)
    excluded: list[ExcludedCandidate] = Field(default_factory=list)
    segments: list[RouteSegment] = Field(default_factory=list)
    route_coords: list[list[float]] = Field(default_factory=list)
    replaced_stops: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class SolverSummary(BaseModel):
    """Compact metric row for comparing greedy, exact B&B, and OR-Tools."""

    solver: SolverName
    label: str
    total_interest: float
    stop_count: int
    stop_ids: list[str]
    stop_names: list[str]
    used_min: float
    entry_cost_usd_per_person: float
    transport_cost_usd: float
    solve_time_ms: float
    states_evaluated: int
    optimality_gap_pct: float = 0.0


class TicketBreakdown(BaseModel):
    """Visitor count split matching Guide §4 discount categories."""

    adults: int = Field(default=0, ge=0)
    students: int = Field(default=0, ge=0)
    seniors: int = Field(default=0, ge=0)
    children_under_6: int = Field(default=0, ge=0)


class GroupCostResult(BaseModel):
    """Itemized group entry fee calculation."""

    total_people: int
    base_per_adult_usd: float
    adults_usd: float
    students_usd: float
    seniors_usd: float
    children_usd: float
    total_usd: float


class ReservationRequest(BaseModel):
    """Reservation payload checked against Guide §9 mandatory fields."""

    tourist_name: str | None = None
    date: str | None = None
    start_time: str | None = None
    start_point: str | None = None
    num_people: int | None = None
    stops_with_eta: list[str] | None = None
    total_duration_min: float | None = None
    total_entry_cost_usd: float | None = None


class ReservationVerdict(BaseModel):
    """Validation result returned by the reservation control system."""

    valid: bool
    missing_fields: list[str] = Field(default_factory=list)
