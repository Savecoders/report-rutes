"""Experiment 02 (Class 3): Free-text schedule normalization & Few-Shot LLM validation.

Default offline mode audits all 48 in-BBox parsed schedules (by mode, split midday closures,
glued tokens, explicit last_entry_min, reservation weekdays, and Monday museum closures) and
verifies parse_llm_schedule_json() on sample Few-Shot JSON outputs against parse_schedule().

With --live (requires GOOGLE_API_KEY), invokes Gemini with build_few_shot_schedule_prompt()
across sampled Geoportal schedule strings and measures exact agreement vs. parse_schedule().

Usage:
    cd backend && uv run python ../experiments/02_schedule_few_shot.py
    cd backend && uv run python ../experiments/02_schedule_few_shot.py --live --sample 10
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from ruta_patrimonial.config import get_settings
from ruta_patrimonial.domain.constants import WEEKDAY_NAMES_ES
from ruta_patrimonial.domain.models import PoiRecord, ScheduleSpec
from ruta_patrimonial.ingestion.fichas_parser import load_catalog_json
from ruta_patrimonial.ingestion.schedule_llm_parser import (
    build_few_shot_schedule_prompt,
    parse_llm_schedule_json,
)
from ruta_patrimonial.ingestion.schedule_parser import parse_schedule
from ruta_patrimonial.routing.constraints import check_static_schedule_eligibility, format_hhmm

RESULTS_PATH = Path(__file__).resolve().parent / "results" / "02_schedule_few_shot.md"

_DAY_WORDS = r"(?:lunes|martes|miercoles|jueves|viernes|sabados?|domingos?)"
_GLUED_RE = re.compile(rf"(?:{_DAY_WORDS}\d|\d{_DAY_WORDS})", re.IGNORECASE)

# Simulated Few-Shot JSON outputs covering fenced JSON, last_entry_min, split midday,
# reservation weekdays, and mass_only (used for offline verification of parse_llm_schedule_json).
OFFLINE_FEW_SHOT_FIXTURES: list[tuple[str, str, str]] = [
    (
        "ATR-004 (último ingreso + bloque fin de semana)",
        "Miércoles a viernes 09:00 a 16:00 último ingreso 15:30 "
        "Sábados y domingos, de 10:00 a 17:00 último ingreso 16:30",
        """```json
{
  "mode": "fixed",
  "by_weekday": {
    "2": [{"open_min": 540, "close_min": 960, "last_entry_min": 930}],
    "3": [{"open_min": 540, "close_min": 960, "last_entry_min": 930}],
    "4": [{"open_min": 540, "close_min": 960, "last_entry_min": 930}],
    "5": [{"open_min": 600, "close_min": 1020, "last_entry_min": 990}],
    "6": [{"open_min": 600, "close_min": 1020, "last_entry_min": 990}]
  },
  "reservation_weekdays": []
}
```""",
    ),
    (
        "ATR-025 (cierre partido al mediodía)",
        "Lunes a viernes 09h00 a 12h30 y 14h00 a 17h00 sábados de 09h00 a 12h30",
        '{"mode": "fixed", "by_weekday": {'
        '"0": [{"open_min": 540, "close_min": 750, "last_entry_min": null}, {"open_min": 840, "close_min": 1020, "last_entry_min": null}],'
        '"1": [{"open_min": 540, "close_min": 750, "last_entry_min": null}, {"open_min": 840, "close_min": 1020, "last_entry_min": null}],'
        '"2": [{"open_min": 540, "close_min": 750, "last_entry_min": null}, {"open_min": 840, "close_min": 1020, "last_entry_min": null}],'
        '"3": [{"open_min": 540, "close_min": 750, "last_entry_min": null}, {"open_min": 840, "close_min": 1020, "last_entry_min": null}],'
        '"4": [{"open_min": 540, "close_min": 750, "last_entry_min": null}, {"open_min": 840, "close_min": 1020, "last_entry_min": null}],'
        '"5": [{"open_min": 540, "close_min": 750, "last_entry_min": null}]'
        '}, "reservation_weekdays": []}',
    ),
    (
        "ATR-015 (tokens pegados sin espacio)",
        "Martes a domingo09:00 a 16:30",
        '{"mode": "fixed", "by_weekday": {'
        '"1": [{"open_min": 540, "close_min": 990, "last_entry_min": null}],'
        '"2": [{"open_min": 540, "close_min": 990, "last_entry_min": null}],'
        '"3": [{"open_min": 540, "close_min": 990, "last_entry_min": null}],'
        '"4": [{"open_min": 540, "close_min": 990, "last_entry_min": null}],'
        '"5": [{"open_min": 540, "close_min": 990, "last_entry_min": null}],'
        '"6": [{"open_min": 540, "close_min": 990, "last_entry_min": null}]'
        '}, "reservation_weekdays": []}',
    ),
    (
        "Reserva parcial (lunes y martes bajo reserva)",
        "Miércoles a domingo 9h00 a 17h00 Lunes y martes bajo reserva",
        '{"mode": "fixed", "by_weekday": {'
        '"2": [{"open_min": 540, "close_min": 1020, "last_entry_min": null}],'
        '"3": [{"open_min": 540, "close_min": 1020, "last_entry_min": null}],'
        '"4": [{"open_min": 540, "close_min": 1020, "last_entry_min": null}],'
        '"5": [{"open_min": 540, "close_min": 1020, "last_entry_min": null}],'
        '"6": [{"open_min": 540, "close_min": 1020, "last_entry_min": null}]'
        '}, "reservation_weekdays": [0, 1]}',
    ),
    (
        "ATR-098 (solo eucaristías / mass_only)",
        "Iglesia abierta solo para eucaristias de lunes a viernes. 07:00",
        '{"mode": "mass_only", "by_weekday": {}, "reservation_weekdays": []}',
    ),
]


def _strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn"
    )


def _canonical_schedule(spec: ScheduleSpec) -> tuple[object, ...]:
    days = tuple(
        (
            d,
            tuple((iv.open_min, iv.close_min, iv.last_entry_min) for iv in sorted(
                spec.by_weekday[d], key=lambda x: (x.open_min, x.close_min)
            )),
        )
        for d in sorted(spec.by_weekday)
        if spec.by_weekday[d]
    )
    return (spec.mode, days, tuple(sorted(spec.reservation_weekdays)))


def _has_split_midday(poi: PoiRecord) -> bool:
    return any(len(ivs) >= 2 for ivs in poi.schedule.by_weekday.values())


def _has_last_entry(poi: PoiRecord) -> bool:
    return any(
        iv.last_entry_min is not None
        for ivs in poi.schedule.by_weekday.values()
        for iv in ivs
    )


def _has_glued_tokens(poi: PoiRecord) -> bool:
    norm = _strip_accents(poi.schedule.raw_text)
    return bool(_GLUED_RE.search(norm))


def _format_day_list(days: list[int]) -> str:
    return ", ".join(WEEKDAY_NAMES_ES[d] for d in sorted(days))


def _run_live_eval(candidates: list[PoiRecord], sample_size: int) -> tuple[list[dict[str, str]], float]:
    settings = get_settings()
    if not settings.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY no está configurada; no se puede ejecutar --live.")

    from langchain_google_genai import ChatGoogleGenerativeAI

    llm = ChatGoogleGenerativeAI(
        model=settings.gemini_chat_model,
        temperature=0.0,
        google_api_key=settings.google_api_key,
    )

    # Prioritize edge-case schedules first so the live sample tests hard patterns
    ordered = sorted(
        candidates,
        key=lambda p: (
            not _has_split_midday(p),
            not _has_last_entry(p),
            not _has_glued_tokens(p),
            not bool(p.schedule.reservation_weekdays),
            p.schedule.mode == "fixed",
            p.id,
        ),
    )[:sample_size]

    rows: list[dict[str, str]] = []
    exact_matches = 0
    for poi in ordered:
        prompt = build_few_shot_schedule_prompt(poi.schedule.raw_text)
        det_spec = parse_schedule(poi.schedule.raw_text)
        try:
            reply = llm.invoke(prompt)
            raw_out = reply.content if isinstance(reply.content, str) else str(reply.content)
            llm_spec = parse_llm_schedule_json(raw_out, poi.schedule.raw_text)
            ok = _canonical_schedule(det_spec) == _canonical_schedule(llm_spec)
            if ok:
                exact_matches += 1
            rows.append(
                {
                    "id": poi.id,
                    "name": poi.name,
                    "det_mode": det_spec.mode,
                    "llm_mode": llm_spec.mode,
                    "status": "Coincide" if ok else "Difiere",
                }
            )
        except Exception as exc:
            rows.append(
                {
                    "id": poi.id,
                    "name": poi.name,
                    "det_mode": det_spec.mode,
                    "llm_mode": "error_json",
                    "status": f"Error ({type(exc).__name__})",
                }
            )

    rate = (exact_matches / max(1, len(ordered))) * 100.0
    return rows, rate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit 48 in-BBox parsed schedules and validate Few-Shot LLM JSON parsing."
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Invoke Gemini API with build_few_shot_schedule_prompt() (requires GOOGLE_API_KEY).",
    )
    parser.add_argument(
        "--sample",
        type=int,
        default=10,
        help="Number of edge-case schedules to evaluate in --live mode (default: 10).",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    catalog = load_catalog_json(settings.derived_dir / "catalog_enriched.json")
    in_bbox = sorted((p for p in catalog if p.in_graph_bbox), key=lambda p: p.id)
    in_ch = [p for p in in_bbox if p.in_historic_center]

    mode_counts = Counter(p.schedule.mode for p in in_bbox)
    split_pois = [p for p in in_bbox if _has_split_midday(p)]
    glued_pois = [p for p in in_bbox if _has_glued_tokens(p)]
    last_entry_pois = [p for p in in_bbox if _has_last_entry(p)]
    res_day_pois = [p for p in in_bbox if p.schedule.reservation_weekdays]

    mon_closed_ch_museums = [
        p
        for p in in_ch
        if p.poi_type in {"museo_pequeno", "museo_grande"}
        and not check_static_schedule_eligibility(p, weekday=0, month=12)[0]
    ]

    # Offline verification of parse_llm_schedule_json() vs deterministic parse_schedule()
    fixture_rows: list[tuple[str, str, bool]] = []
    fixture_ok = 0
    for label, raw_text, sample_json in OFFLINE_FEW_SHOT_FIXTURES:
        det = parse_schedule(raw_text)
        llm_parsed = parse_llm_schedule_json(sample_json, raw_text)
        matched = _canonical_schedule(det) == _canonical_schedule(llm_parsed)
        if matched:
            fixture_ok += 1
        fixture_rows.append((label, llm_parsed.mode, matched))

    live_rows: list[dict[str, str]] | None = None
    live_rate = 0.0
    if args.live:
        try:
            live_rows, live_rate = _run_live_eval(in_bbox, args.sample)
        except RuntimeError as exc:
            print(f"[02_schedule_few_shot] {exc}", file=sys.stderr)
            return 2

    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    mode_tag = "live (Gemini Few-Shot)" if args.live else "offline (auditoría + dry-run Few-Shot)"
    lines = [
        "# Experimento 02 — Normalización de horarios y validación Few-Shot (Clase 3)",
        "",
        f"_Generado automáticamente el {generated_at} — modo: **{mode_tag}**._",
        "",
        "## 1. Resumen de los 48 horarios dentro del BBox del grafo",
        "",
        f"Total analizado: **{len(in_bbox)} atractivos** ({len(in_ch)} en parroquia Centro Histórico + "
        f"{len(in_bbox) - len(in_ch)} adyacentes dentro del radio de 1,8 km).",
        "",
        "| Modo de horario (`ScheduleMode`) | Cantidad | Descripción |",
        "|---|---:|---|",
    ]
    mode_desc = {
        "fixed": "Rangos horarios explícitos por día de semana",
        "always_open": "Abierto 24 horas (plazas y espacios públicos)",
        "by_event": "Según función, evento o activación cultural",
        "mass_only": "Solo eucaristías (no visitable con fines turísticos, Rec §3)",
        "december_reservation": "Abre únicamente en diciembre bajo reserva",
        "parish_office": "Horario de despacho parroquial",
        "missing": "Sin horario registrado en la ficha del geoportal",
    }
    for mode, count in sorted(mode_counts.items(), key=lambda x: (-x[1], x[0])):
        lines.append(f"| `{mode}` | {count} | {mode_desc.get(mode, '—')} |")

    lines.extend(
        [
            "",
            "## 2. Patrones complejos detectados en las fichas del Geoportal",
            "",
            "| Patrón | Cantidad | Atractivos (ID) |",
            "|---|---:|---|",
            f"| Cierre partido al mediodía (≥ 2 intervalos/día) | {len(split_pois)} | "
            + (", ".join(f"`{p.id}`" for p in split_pois) or "Ninguno")
            + " |",
            f"| Tokens pegados sin espacio (ej. `domingo09:00`) | {len(glued_pois)} | "
            + (", ".join(f"`{p.id}`" for p in glued_pois) or "Ninguno")
            + " |",
            f"| Restricción explícita `último ingreso` | {len(last_entry_pois)} | "
            + (", ".join(f"`{p.id}`" for p in last_entry_pois) or "Ninguno")
            + " |",
            f"| Días bajo reserva (`reservation_weekdays`) | {len(res_day_pois)} | "
            + (", ".join(f"`{p.id}`" for p in res_day_pois) or "Ninguno")
            + " |",
            f"| Museos del Centro Histórico cerrados los lunes | {len(mon_closed_ch_museums)} | "
            + (", ".join(f"`{p.id}`" for p in mon_closed_ch_museums) or "Ninguno")
            + " |",
            "",
            "### Detalle de casos borde dentro del BBox",
            "",
            "| ID | Atractivo | Modo | Patrón destacado | Texto original de la ficha |",
            "|---|---|---|---|---|",
        ]
    )

    edge_ids: set[str] = (
        {p.id for p in split_pois}
        | {p.id for p in glued_pois}
        | {p.id for p in last_entry_pois}
        | {p.id for p in res_day_pois}
        | {p.id for p in in_bbox if p.schedule.mode != "fixed"}
    )
    for p in in_bbox:
        if p.id not in edge_ids:
            continue
        tags: list[str] = []
        if p in split_pois:
            tags.append("cierre mediodía")
        if p in glued_pois:
            tags.append("tokens pegados")
        if p in last_entry_pois:
            le_vals = sorted(
                {
                    format_hhmm(iv.last_entry_min)
                    for ivs in p.schedule.by_weekday.values()
                    for iv in ivs
                    if iv.last_entry_min is not None
                }
            )
            tags.append(f"último ingreso ({', '.join(le_vals)})")
        if p.schedule.reservation_weekdays:
            tags.append(f"reserva: {_format_day_list(p.schedule.reservation_weekdays)}")
        if p.schedule.mode != "fixed":
            tags.append(f"modo {p.schedule.mode}")
        raw_clean = p.schedule.raw_text.replace("|", "\\|")
        lines.append(
            f"| `{p.id}` | {p.name} | `{p.schedule.mode}` | {', '.join(tags)} | `{raw_clean}` |"
        )

    lines.extend(
        [
            "",
            "## 3. Verificación offline de `parse_llm_schedule_json()` (Few-Shot JSON)",
            "",
            "Se valida que el parser JSON de salida del prompt Few-Shot "
            "(`build_few_shot_schedule_prompt`) produzca objetos `ScheduleSpec` "
            "idénticos al parser determinista `parse_schedule()` (incluyendo limpieza de bloques ```` ```json ````).",
            "",
            "| Caso de prueba Few-Shot | Modo extraído | Coincidencia exacta vs. `parse_schedule()` |",
            "|---|---|---|",
        ]
    )
    for label, mode, matched in fixture_rows:
        lines.append(f"| {label} | `{mode}` | {'Sí' if matched else 'No'} |")
    lines.append(
        f"\n**Resultado dry-run offline:** **{fixture_ok}/{len(fixture_rows)}** "
        f"(`{(fixture_ok / len(fixture_rows)) * 100:.1f}%`) coincidencias exactas."
    )

    if live_rows is not None:
        lines.extend(
            [
                "",
                f"## 4. Evaluación en vivo con Gemini (`{settings.gemini_chat_model}`, `n={len(live_rows)}`)",
                "",
                "| ID | Atractivo | Determinista | Gemini Few-Shot | Resultado |",
                "|---|---|---|---|---|",
            ]
        )
        for r in live_rows:
            lines.append(
                f"| `{r['id']}` | {r['name']} | `{r['det_mode']}` | `{r['llm_mode']}` | {r['status']} |"
            )
        lines.append(f"\n**Tasa de acuerdo exacto en vivo:** **{live_rate:.1f}%**.")
    else:
        lines.extend(
            [
                "",
                "## 4. Evaluación en vivo con Gemini (`--live`)",
                "",
                "_No ejecutada en esta corrida offline._ Para medir la concordancia exacta "
                "frente a Gemini con `GOOGLE_API_KEY` configurada:",
                "",
                "```bash",
                "cd backend && uv run python ../experiments/02_schedule_few_shot.py --live --sample 10",
                "```",
            ]
        )

    lines.append("")
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text("\n".join(lines), encoding="utf-8")

    print(
        f"[02_schedule_few_shot] OK -> {RESULTS_PATH}\n"
        f"  48 in-BBox modes: {dict(mode_counts)}\n"
        f"  split_midday={len(split_pois)}, glued={len(glued_pois)}, "
        f"last_entry={len(last_entry_pois)}, reservation_days={len(res_day_pois)}, "
        f"monday_closed_ch_museums={len(mon_closed_ch_museums)}\n"
        f"  offline Few-Shot JSON fixtures: {fixture_ok}/{len(fixture_rows)} exact match"
    )
    return 0 if fixture_ok == len(fixture_rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
