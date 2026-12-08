"""Mandatory 8-field reservation validator from Guide §9."""

from __future__ import annotations

from ruta_patrimonial.domain.models import ReservationRequest, ReservationVerdict


def _is_blank(value: str | None) -> bool:
    return value is None or not value.strip()


def validate_reservation(request: ReservationRequest) -> ReservationVerdict:
    """Verify all 8 Guide §9 mandatory reservation fields are present and valid."""
    missing: list[str] = []

    if _is_blank(request.tourist_name):
        missing.append("nombre del turista")
    if _is_blank(request.date):
        missing.append("fecha")
    if _is_blank(request.start_time):
        missing.append("hora de inicio")
    if _is_blank(request.start_point):
        missing.append("punto de inicio")
    if request.num_people is None or request.num_people <= 0:
        missing.append("número de personas")
    if not request.stops_with_eta or all(_is_blank(s) for s in request.stops_with_eta):
        missing.append("lista de lugares en orden de visita con hora estimada de llegada")
    if request.total_duration_min is None or request.total_duration_min <= 0:
        missing.append("duración total")
    if request.total_entry_cost_usd is None or request.total_entry_cost_usd < 0:
        missing.append("costo total de entradas")

    return ReservationVerdict(valid=len(missing) == 0, missing_fields=missing)
