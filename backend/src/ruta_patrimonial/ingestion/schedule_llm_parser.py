"""Few-Shot LLM schedule normalizer (Class 3 / Enunciado L64 verification utility)."""

from __future__ import annotations

import json
import re
from typing import Any

from ruta_patrimonial.domain.models import ScheduleSpec, TimeInterval

FEW_SHOT_SCHEDULE_PROMPT = """Eres un normalizador estricto de horarios turísticos de Quito.
Convierte un texto libre de horario en JSON válido usando únicamente este esquema:
{
  "mode": "fixed" | "always_open" | "by_event" | "december_reservation" | "mass_only" | "parish_office" | "missing",
  "by_weekday": {"0": [{"open_min": 540, "close_min": 1020, "last_entry_min": null}]},
  "reservation_weekdays": []
}
Donde 0=lunes, 1=martes, 2=miércoles, 3=jueves, 4=viernes, 5=sábado, 6=domingo, y los minutos se cuentan desde las 00:00.
Responde SOLO con el objeto JSON, sin texto adicional.

Ejemplo 1:
Entrada: "Miércoles a viernes 09:00 a 16:00 último ingreso 15:30"
Salida: {"mode": "fixed", "by_weekday": {"2": [{"open_min": 540, "close_min": 960, "last_entry_min": 930}], "3": [{"open_min": 540, "close_min": 960, "last_entry_min": 930}], "4": [{"open_min": 540, "close_min": 960, "last_entry_min": 930}]}, "reservation_weekdays": []}

Ejemplo 2:
Entrada: "De lunes a sábado de: 09h00 a 13h00, 14h00 a 17h00."
Salida: {"mode": "fixed", "by_weekday": {"0": [{"open_min": 540, "close_min": 780, "last_entry_min": null}, {"open_min": 840, "close_min": 1020, "last_entry_min": null}], "1": [{"open_min": 540, "close_min": 780, "last_entry_min": null}, {"open_min": 840, "close_min": 1020, "last_entry_min": null}], "2": [{"open_min": 540, "close_min": 780, "last_entry_min": null}, {"open_min": 840, "close_min": 1020, "last_entry_min": null}], "3": [{"open_min": 540, "close_min": 780, "last_entry_min": null}, {"open_min": 840, "close_min": 1020, "last_entry_min": null}], "4": [{"open_min": 540, "close_min": 780, "last_entry_min": null}, {"open_min": 840, "close_min": 1020, "last_entry_min": null}], "5": [{"open_min": 540, "close_min": 780, "last_entry_min": null}, {"open_min": 840, "close_min": 1020, "last_entry_min": null}]}, "reservation_weekdays": []}

Ejemplo 3:
Entrada: "Miércoles a domingo 9h00 a 17h00 Lunes y martes bajo reserva"
Salida: {"mode": "fixed", "by_weekday": {"2": [{"open_min": 540, "close_min": 1020, "last_entry_min": null}], "3": [{"open_min": 540, "close_min": 1020, "last_entry_min": null}], "4": [{"open_min": 540, "close_min": 1020, "last_entry_min": null}], "5": [{"open_min": 540, "close_min": 1020, "last_entry_min": null}], "6": [{"open_min": 540, "close_min": 1020, "last_entry_min": null}]}, "reservation_weekdays": [0, 1]}

Entrada: "{raw_text}"
Salida:"""


def parse_llm_schedule_json(raw_llm_output: str, original_text: str) -> ScheduleSpec:
    """Validate JSON returned by the Few-Shot LLM schedule prompt into a ScheduleSpec."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_llm_output.strip(), flags=re.IGNORECASE)
    payload: dict[str, Any] = json.loads(cleaned)
    raw_by_day = payload.get("by_weekday") or {}
    by_weekday = {
        int(day_key): [TimeInterval(**item) for item in intervals]
        for day_key, intervals in raw_by_day.items()
    }
    return ScheduleSpec(
        mode=payload["mode"],
        by_weekday=by_weekday,
        reservation_weekdays=[int(d) for d in payload.get("reservation_weekdays", [])],
        raw_text=original_text,
        parse_source="llm_few_shot",
    )


def build_few_shot_schedule_prompt(raw_text: str) -> str:
    """Format the Few-Shot prompt for a single Geoportal schedule string."""
    return FEW_SHOT_SCHEDULE_PROMPT.replace("{raw_text}", raw_text.replace('"', "'"))
