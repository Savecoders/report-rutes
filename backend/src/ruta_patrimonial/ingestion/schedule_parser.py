"""Deterministic free-text Spanish schedule parser covering all ficha formats."""

from __future__ import annotations

import re
import unicodedata

from ruta_patrimonial.domain.models import ScheduleSpec, TimeInterval

_DAY_MAP: dict[str, int] = {
    "lunes": 0,
    "martes": 1,
    "miercoles": 2,
    "jueves": 3,
    "viernes": 4,
    "sabado": 5,
    "sabados": 5,
    "domingo": 6,
    "domingos": 6,
}

_DAY_WORDS = r"(?:lunes|martes|miercoles|jueves|viernes|sabados?|domingos?)"
_TIME_TOKEN = r"(\d{1,2})\s*(?:[:hH]\s*(\d{2})|\s*(am|pm))(?:\s*(am|pm))?"
_RANGE_RE = re.compile(
    rf"{_TIME_TOKEN}\s*(?:a|al|-|–|hasta(?:\s+las)?)\s*{_TIME_TOKEN}",
    re.IGNORECASE,
)
_UNTIL_RE = re.compile(rf"hasta(?:\s+las)?\s*{_TIME_TOKEN}", re.IGNORECASE)
_LAST_ENTRY_RE = re.compile(
    rf"ultimo\s+ingreso\s*(?:a\s+las\s*)?{_TIME_TOKEN}",
    re.IGNORECASE,
)


def _strip_accents(text: str) -> str:
    return "".join(
        ch
        for ch in unicodedata.normalize("NFD", text)
        if unicodedata.category(ch) != "Mn"
    )


def _to_minutes(hour_s: str, min_s: str | None, ampm1: str | None, ampm2: str | None) -> int:
    hour = int(hour_s)
    minute = int(min_s) if min_s is not None else 0
    ampm = (ampm1 or ampm2 or "").lower()
    if ampm == "pm" and hour < 12:
        hour += 12
    elif ampm == "am" and hour == 12:
        hour = 0
    return max(0, min(1440, hour * 60 + minute))


def _expand_day_range(start_day: int, end_day: int) -> list[int]:
    if start_day <= end_day:
        return list(range(start_day, end_day + 1))
    return list(range(start_day, 7)) + list(range(0, end_day + 1))


def _extract_weekdays(header: str) -> list[int]:
    """Parse weekday sets from a clause prefix like 'lunes a viernes' or 'fines de semana'."""
    h = header.lower()
    days: set[int] = set()

    if "todos los dias" in h:
        return list(range(7))
    if "fines de semana" in h or "fin de semana" in h:
        days.update((5, 6))

    # Match explicit ranges first (e.g. 'lunes a jueves')
    for m in re.finditer(rf"\b({_DAY_WORDS})\s*(?:a|al|-|–)\s*({_DAY_WORDS})\b", h):
        days.update(_expand_day_range(_DAY_MAP[m.group(1)], _DAY_MAP[m.group(2)]))

    # Match standalone days
    for m in re.finditer(rf"\b({_DAY_WORDS})\b", h):
        days.add(_DAY_MAP[m.group(1)])

    return sorted(days)


def _normalize_glued_tokens(text: str) -> str:
    """Insert missing spaces between digits and day names (e.g., 'domingo09:00', '17h00sabados')."""
    s = _strip_accents(text).lower()
    # Replace '/' between clauses with '; '
    s = s.replace("/", "; ")
    # Separate letters glued directly to digits (e.g., domingo09:00 -> domingo 09:00),
    # while preserving '09h00' time markers and 'am'/'pm'.
    s = re.sub(rf"({_DAY_WORDS})(\d)", r"\1 \2", s)
    s = re.sub(rf"(\d)({_DAY_WORDS})", r"\1; \2", s)
    s = re.sub(r"(\d)(fines?\s+de\s+semana)", r"\1; \2", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def parse_schedule(raw_text: str | None) -> ScheduleSpec:
    """Parse a free-text Geoportal schedule into a structured ScheduleSpec."""
    raw = (raw_text or "").strip()
    if not raw:
        return ScheduleSpec(mode="missing", raw_text="", parse_source="deterministic")

    norm = _normalize_glued_tokens(raw)

    # 1. Special non-fixed modes
    if "24 horas" in norm:
        return ScheduleSpec(
            mode="always_open",
            by_weekday={d: [TimeInterval(open_min=0, close_min=1440)] for d in range(7)},
            raw_text=raw,
            parse_source="deterministic",
        )
    if "solo en diciembre" in norm and "reserv" in norm:
        return ScheduleSpec(
            mode="december_reservation",
            raw_text=raw,
            parse_source="deterministic",
            notes="Abre únicamente en diciembre bajo reservación previa.",
        )
    if "solo para eucarist" in norm:
        return ScheduleSpec(
            mode="mass_only",
            raw_text=raw,
            parse_source="deterministic",
            notes="Abierta solo para eucaristías; sin visitas turísticas durante misa (Rec §3).",
        )
    if "despacho parroquial" in norm:
        return ScheduleSpec(
            mode="parish_office",
            raw_text=raw,
            parse_source="deterministic",
            notes="Horario de despacho parroquial y misas.",
        )
    if any(
        kw in norm
        for kw in (
            "dependiendo de la funcion",
            "eventos programados",
            "activaciones de gestores",
            "bajo reservacion",
            "previa cita",
            "previa reserva",
        )
    ) and not _RANGE_RE.search(norm):
        return ScheduleSpec(
            mode="by_event",
            raw_text=raw,
            parse_source="deterministic",
            notes="Horario sujeto a programación de eventos o reserva previa.",
        )

    # 2. Dual Basílica schedule: prefer "Torres" hours for the 60-min tower visit
    notes: str | None = None
    working = norm
    if working.startswith("torres ") and "iglesia" in working:
        working = working.split("iglesia", 1)[0].removeprefix("torres ").strip(" -:,.")
        notes = "Se aplica horario de Torres (09:00–17:00) para la visita con subida (Guía §3)."

    # 3. Extract reservation-only weekdays suffix (e.g., 'lunes y martes bajo reserva')
    reservation_weekdays: list[int] = []
    res_match = re.search(
        rf"((?:{_DAY_WORDS}|y|,|\s)+)\s+bajo\s+reserv(?:a|aciones)?",
        working,
    )
    if res_match:
        reservation_weekdays = _extract_weekdays(res_match.group(1))
        working = (working[: res_match.start()] + " " + working[res_match.end() :]).strip()

    # 4. Split into weekday clauses wherever a new day expression follows a time token
    clause_starts = [
        m.start()
        for m in re.finditer(
            rf"(?:^|[;,.\s]\s*)(?:de\s+)?(?:y\s+)?"
            rf"(?:todos\s+los\s+dias|fines?\s+de\s+semana|{_DAY_WORDS})",
            working,
        )
    ]

    clauses: list[str] = []
    if clause_starts:
        # Merge adjacent day headers that belong to the same clause (no digits between them)
        merged_starts = [clause_starts[0]]
        for pos in clause_starts[1:]:
            between = working[merged_starts[-1] : pos]
            if re.search(r"\d", between):
                merged_starts.append(pos)
        for i, pos in enumerate(merged_starts):
            end = merged_starts[i + 1] if i + 1 < len(merged_starts) else len(working)
            chunk = working[pos:end].strip(" ,;.")
            if chunk:
                clauses.append(chunk)
    else:
        clauses = [working]

    by_weekday: dict[int, list[TimeInterval]] = {}
    last_open_min: int | None = None

    for clause in clauses:
        days = _extract_weekdays(clause)
        if not days:
            days = list(range(7))

        # Check optional 'último ingreso HH:MM'
        last_entry_min: int | None = None
        le_match = _LAST_ENTRY_RE.search(clause)
        clause_for_ranges = clause
        if le_match:
            last_entry_min = _to_minutes(*le_match.groups())
            clause_for_ranges = (
                clause[: le_match.start()] + " " + clause[le_match.end() :]
            )

        intervals: list[TimeInterval] = []
        for rm in _RANGE_RE.finditer(clause_for_ranges):
            o_min = _to_minutes(*rm.groups()[:4])
            c_min = _to_minutes(*rm.groups()[4:])
            if c_min > o_min:
                intervals.append(
                    TimeInterval(
                        open_min=o_min,
                        close_min=c_min,
                        last_entry_min=last_entry_min,
                    )
                )
                last_open_min = o_min

        # Fallback: 'domingo hasta las 13h00' inherits open time from previous clause
        if not intervals and last_open_min is not None:
            um = _UNTIL_RE.search(clause_for_ranges)
            if um:
                c_min = _to_minutes(*um.groups())
                if c_min > last_open_min:
                    intervals.append(
                        TimeInterval(
                            open_min=last_open_min,
                            close_min=c_min,
                            last_entry_min=last_entry_min,
                        )
                    )

        if intervals:
            for d in days:
                existing = by_weekday.setdefault(d, [])
                existing.extend(intervals)

    if not by_weekday:
        return ScheduleSpec(
            mode="by_event",
            reservation_weekdays=reservation_weekdays,
            raw_text=raw,
            parse_source="deterministic",
            notes="Horario en texto libre sin rangos numéricos reconocibles.",
        )

    return ScheduleSpec(
        mode="fixed",
        by_weekday=by_weekday,
        reservation_weekdays=reservation_weekdays,
        raw_text=raw,
        parse_source="deterministic",
        notes=notes,
    )
