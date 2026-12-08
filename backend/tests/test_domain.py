"""Unit tests for pure domain constants, models, pricing, and reservation validation."""

from __future__ import annotations

import pytest

from ruta_patrimonial.domain.constants import (
    LUNCH_MIN_DURATION_MIN,
    LUNCH_WINDOW_END_MIN,
    LUNCH_WINDOW_START_MIN,
    MAX_CONSECUTIVE_LARGE_MUSEUMS,
    MIN_INTEREST_THRESHOLD,
    PANECILLO_TAXI_MINUTES,
    PANECILLO_TAXI_USD_PER_TRIP,
    WALK_SPEED_FLAT_KMH,
    WALK_SPEED_SLOPE_KMH,
)
from ruta_patrimonial.domain.models import ReservationRequest, TicketBreakdown
from ruta_patrimonial.domain.pricing import calculate_group_entry_cost
from ruta_patrimonial.domain.validation import validate_reservation


def test_guide_constants_match_knowledge_base() -> None:
    assert WALK_SPEED_FLAT_KMH == 3.5
    assert WALK_SPEED_SLOPE_KMH == 2.5
    assert MIN_INTEREST_THRESHOLD == 0.35
    assert LUNCH_WINDOW_START_MIN == 13 * 60
    assert LUNCH_WINDOW_END_MIN == 14 * 60 + 30
    assert LUNCH_MIN_DURATION_MIN == 45
    assert MAX_CONSECUTIVE_LARGE_MUSEUMS == 2
    assert PANECILLO_TAXI_MINUTES == 10
    assert PANECILLO_TAXI_USD_PER_TRIP == 3.0


def test_group_entry_cost_applies_guide_discounts() -> None:
    # Base cost per adult = $12.00 (e.g., church $5 + large museum $4 + small museum $3)
    # 2 adults ($24) + 1 student 50% ($6) + 1 senior 50% ($6) + 2 children <6 ($0) = $36.00
    breakdown = TicketBreakdown(adults=2, students=1, seniors=1, children_under_6=2)
    result = calculate_group_entry_cost(base_per_adult_usd=12.0, breakdown=breakdown)
    assert result.total_people == 6
    assert result.total_usd == pytest.approx(36.0)
    assert result.adults_usd == pytest.approx(24.0)
    assert result.students_usd == pytest.approx(6.0)
    assert result.seniors_usd == pytest.approx(6.0)
    assert result.children_usd == pytest.approx(0.0)


def test_group_entry_cost_rejects_negative_base() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        calculate_group_entry_cost(-1.0, TicketBreakdown(adults=1))


def test_reservation_validation_reports_missing_num_people() -> None:
    req = ReservationRequest(
        tourist_name="Ana Pérez",
        date="2026-12-09",
        start_time="10:00",
        start_point="Plaza Grande",
        num_people=None,
        stops_with_eta=["10:05 Iglesia Compañía de Jesús", "13:00 Mercado Central de Quito"],
        total_duration_min=220,
        total_entry_cost_usd=12.0,
    )
    verdict = validate_reservation(req)
    assert verdict.valid is False
    assert verdict.missing_fields == ["número de personas"]


def test_reservation_validation_blocks_zero_people_and_empty_stops() -> None:
    req = ReservationRequest(
        tourist_name="  ",
        date="2026-12-09",
        start_time="",
        start_point="Plaza Grande",
        num_people=0,
        stops_with_eta=[],
        total_duration_min=0,
        total_entry_cost_usd=None,
    )
    verdict = validate_reservation(req)
    assert verdict.valid is False
    assert len(verdict.missing_fields) == 6
    assert "nombre del turista" in verdict.missing_fields
    assert "hora de inicio" in verdict.missing_fields
    assert "número de personas" in verdict.missing_fields
    assert "lista de lugares en orden de visita con hora estimada de llegada" in verdict.missing_fields
    assert "duración total" in verdict.missing_fields
    assert "costo total de entradas" in verdict.missing_fields


def test_reservation_validation_passes_when_all_8_fields_present() -> None:
    req = ReservationRequest(
        tourist_name="Carlos Mendoza",
        date="2026-12-09",
        start_time="10:00",
        start_point="Plaza Grande",
        num_people=2,
        stops_with_eta=["10:04 Iglesia Compañía de Jesús", "13:00 Mercado Central de Quito"],
        total_duration_min=195.0,
        total_entry_cost_usd=0.0,  # Free itinerary is still valid!
    )
    verdict = validate_reservation(req)
    assert verdict.valid is True
    assert verdict.missing_fields == []
