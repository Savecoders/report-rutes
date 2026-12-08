"""Symbolic scheduling and domain constraints shared across all OPTW solvers."""

from __future__ import annotations

from datetime import date

from ruta_patrimonial.domain.constants import (
    LUNCH_MIN_DURATION_MIN,
    LUNCH_WINDOW_END_MIN,
    LUNCH_WINDOW_START_MIN,
    MAX_CONSECUTIVE_LARGE_MUSEUMS,
    WEEKDAY_NAMES_ES,
)
from ruta_patrimonial.domain.models import ExclusionReasonCode, PoiRecord

# San Juan POIs explicitly avoided for wheelchair users (Recomendaciones §6)
WHEELCHAIR_RESTRICTED_IDS: frozenset[str] = frozenset({"ATR-031", "ATR-006"})


def parse_hhmm(value: str) -> int:
    """Convert 'HH:MM' or 'HHhMM' string to integer minutes since 00:00."""
    cleaned = value.strip().lower().replace("h", ":")
    parts = cleaned.split(":")
    hour = int(parts[0])
    minute = int(parts[1]) if len(parts) > 1 and parts[1] else 0
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Invalid time string: {value!r}")
    return hour * 60 + minute


def format_hhmm(minutes: float) -> str:
    """Format integer/float minutes since 00:00 as 'HH:MM'."""
    total = int(round(minutes)) % (24 * 60)
    return f"{total // 60:02d}:{total % 60:02d}"


def parse_date_iso(value: str) -> tuple[str, int, int, str]:
    """Parse 'YYYY-MM-DD' into (iso_str, weekday 0=Mon..6=Sun, month 1..12, weekday_name_es)."""
    d = date.fromisoformat(value.strip())
    wd = d.weekday()
    return d.isoformat(), wd, d.month, WEEKDAY_NAMES_ES[wd]


def needs_lunch_block(start_min: int, end_min: int) -> bool:
    """Return True when the tour overlaps the 13:00-14:30 lunch window by at least 45 min."""
    overlap = min(end_min, LUNCH_WINDOW_END_MIN) - max(start_min, LUNCH_WINDOW_START_MIN)
    return overlap >= LUNCH_MIN_DURATION_MIN


def check_static_schedule_eligibility(
    poi: PoiRecord,
    weekday: int,
    month: int,
) -> tuple[bool, ExclusionReasonCode | None, str | None]:
    """Verify whether a POI can potentially be visited on the given weekday/month."""
    sched = poi.schedule
    if sched.mode == "always_open":
        return True, None, None
    if sched.mode == "mass_only":
        return (
            False,
            "mass_only",
            "Solo abre para eucaristías; no se permiten visitas turísticas durante misa (Rec §3).",
        )
    if sched.mode == "december_reservation":
        if month != 12:
            return (
                False,
                "closed_at_arrival",
                "Abre únicamente en diciembre bajo reservación previa.",
            )
        return (
            False,
            "reservation_required",
            "Requiere reservación previa (solo abre en diciembre bajo reserva).",
        )
    if sched.mode in {"by_event", "parish_office"}:
        return (
            False,
            "by_event_only",
            f"Horario sujeto a eventos/programación previa ({sched.raw_text}).",
        )
    if sched.mode == "missing":
        return (
            False,
            "by_event_only",
            "La ficha del geoportal no registra horario de atención.",
        )

    if weekday in sched.reservation_weekdays and weekday not in sched.by_weekday:
        day_name = WEEKDAY_NAMES_ES[weekday]
        return (
            False,
            "reservation_required",
            f"Los {day_name} atiende únicamente bajo reserva previa ({sched.raw_text}).",
        )

    intervals = sched.by_weekday.get(weekday, [])
    if not intervals:
        day_name = WEEKDAY_NAMES_ES[weekday]
        return (
            False,
            "closed_at_arrival",
            f"Cerrado los {day_name} ({sched.raw_text}).",
        )
    return True, None, None


def is_open_for_visit(
    poi: PoiRecord,
    weekday: int,
    month: int,
    arrival_min: int,
) -> tuple[bool, ExclusionReasonCode | None, str | None]:
    """Verify whether a POI is open at the exact estimated arrival time (incl. last entry)."""
    ok, code, reason = check_static_schedule_eligibility(poi, weekday, month)
    if not ok:
        return False, code, reason

    sched = poi.schedule
    if sched.mode == "always_open":
        return True, None, None

    intervals = sched.by_weekday.get(weekday, [])
    for iv in intervals:
        if iv.open_min <= arrival_min < iv.close_min:
            if iv.last_entry_min is not None and arrival_min > iv.last_entry_min:
                return (
                    False,
                    "past_last_entry",
                    f"Llegada ({format_hhmm(arrival_min)}) supera último ingreso "
                    f"({format_hhmm(iv.last_entry_min)}).",
                )
            return True, None, None

    return (
        False,
        "closed_at_arrival",
        f"Cerrado a las {format_hhmm(arrival_min)} ({sched.raw_text}).",
    )


def departure_warning_if_closing(poi: PoiRecord, weekday: int, arrival_min: int, departure_min: int) -> str | None:
    """Return a soft warning if the visit finishes after the listed closing time."""
    if poi.schedule.mode != "fixed":
        return None
    for iv in poi.schedule.by_weekday.get(weekday, []):
        if iv.open_min <= arrival_min < iv.close_min and departure_min > iv.close_min:
            return (
                f"Cierra a las {format_hhmm(iv.close_min)}; "
                f"conviene acortar la visita {departure_min - iv.close_min} min."
            )
    return None


def exceeds_large_museum_streak(consecutive_large: int, poi: PoiRecord) -> bool:
    """Enforce Guide §6: no more than 2 consecutive large museums."""
    return poi.is_large_museum and consecutive_large >= MAX_CONSECUTIVE_LARGE_MUSEUMS


def passes_wheelchair_rule(poi: PoiRecord) -> tuple[bool, str | None]:
    """Enforce Recomendaciones §6: avoid San Juan climbs and disconnected stair nodes."""
    if poi.id in WHEELCHAIR_RESTRICTED_IDS:
        return (
            False,
            "Excluido en modo silla de ruedas: ubicado en subida de San Juan (Rec §6).",
        )
    if not poi.wheelchair_reachable:
        return (
            False,
            "Sin acceso peatonal continuo libre de escaleras en el grafo.",
        )
    return True, None
