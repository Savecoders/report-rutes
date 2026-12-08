"""Request and response schemas for the FastAPI HTTP layer."""

from __future__ import annotations

import re
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, Field

from ruta_patrimonial.domain.models import ItineraryResult, PoiRecord, SolverName, SolverSummary
from ruta_patrimonial.routing.planner import CandidateInput

_THREAD_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def validate_thread_id(thread_id: str) -> str:
    """Reject empty or path-traversal thread IDs before indexing state or file exports."""
    cleaned = (thread_id or "").strip()
    if not _THREAD_ID_RE.match(cleaned):
        raise HTTPException(
            status_code=400,
            detail="thread_id debe tener entre 1 y 64 caracteres alfanuméricos, '-' o '_'.",
        )
    return cleaned


class HealthResponse(BaseModel):
    status: str = "ok"
    catalog_total: int
    catalog_in_bbox: int
    catalog_historic_center: int
    graph_loaded: bool
    graph_stats: dict[str, int] = Field(default_factory=dict)
    chroma_ready: bool
    llm_ready: bool
    chat_model: str
    embedding_model: str
    checkpointer_backend: str
    phoenix_enabled: bool


class PoiListResponse(BaseModel):
    total: int
    items: list[PoiRecord]


class ChatStreamJsonRequest(BaseModel):
    thread_id: str = "default"
    message: str = Field(min_length=1, max_length=4000)
    wheelchair: bool | None = None
    rain: bool | None = None


class RouteCompareRequest(BaseModel):
    thread_id: str | None = None
    start_poi_id: str | None = "ATR-148"
    start_name: str | None = None
    start_lat: float | None = None
    start_lon: float | None = None
    candidates: list[CandidateInput] = Field(min_length=1)
    start_time: str = "10:00"
    budget_min: int = Field(default=240, gt=0, le=720)
    date_iso: str = "2026-12-09"
    excluded_types: list[str] = Field(default_factory=list)
    must_include_ids: list[str] = Field(default_factory=list)
    wheelchair_mode: bool = False
    rain_mode: bool = False
    include_lunch: bool | None = None
    solver: SolverName = "branch_and_bound"


class RouteCompareResponse(BaseModel):
    itinerary: ItineraryResult
    geojson: dict[str, Any]
    comparison: list[SolverSummary]
    folium_url: str | None = None


class ReservationListResponse(BaseModel):
    total: int
    items: list[dict[str, str]]
