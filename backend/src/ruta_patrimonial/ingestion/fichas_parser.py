"""CRLF-safe parser and enricher for docs/datos_mapa/fichas_atractivos_turisticos.txt."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

from ruta_patrimonial.domain.constants import (
    GRAPH_BBOX_LAT_MAX,
    GRAPH_BBOX_LAT_MIN,
    GRAPH_BBOX_LON_MAX,
    GRAPH_BBOX_LON_MIN,
)
from ruta_patrimonial.domain.models import PoiRecord
from ruta_patrimonial.ingestion.overrides import KNOWN_DUPLICATES, POI_OVERRIDES
from ruta_patrimonial.ingestion.schedule_parser import parse_schedule

DBF_TRUNCATION_BYTE_THRESHOLD = 252


def _norm_key(value: str) -> str:
    stripped = "".join(
        ch for ch in unicodedata.normalize("NFD", value) if unicodedata.category(ch) != "Mn"
    )
    return stripped.strip().lower()


def _parse_pets(raw_value: str | None) -> bool | None:
    if raw_value is None:
        return None
    norm = _norm_key(raw_value)
    if norm in {"si", "yes", "true"}:
        return True
    if norm in {"no", "false"}:
        return False
    return None


def _in_bbox(lat: float, lon: float) -> bool:
    return (
        GRAPH_BBOX_LAT_MIN <= lat <= GRAPH_BBOX_LAT_MAX
        and GRAPH_BBOX_LON_MIN <= lon <= GRAPH_BBOX_LON_MAX
    )


def _is_truncated_dbf(description: str) -> bool:
    byte_len = len(description.encode("utf-8"))
    return byte_len >= DBF_TRUNCATION_BYTE_THRESHOLD and not description.endswith(".")


def load_enriched_catalog(fichas_path: Path) -> list[PoiRecord]:
    """Read Geoportal fichas with universal newline handling and attach derived metadata."""
    # Universal newlines normalize CRLF (\r\n) safely even if raw bytes use Windows endings.
    raw_text = fichas_path.read_text(encoding="utf-8", errors="strict")
    lines = raw_text.splitlines()

    blocks: list[list[str]] = []
    current: list[str] = []
    seen_first_sep = False
    for line in lines:
        if line.strip() == "---":
            if seen_first_sep and current:
                blocks.append(current)
                current = []
            seen_first_sep = True
            continue
        if seen_first_sep:
            current.append(line)
    if seen_first_sep and current:
        blocks.append(current)

    records: list[PoiRecord] = []
    for block in blocks:
        fields: dict[str, str] = {}
        for line in block:
            if ": " in line:
                key, value = line.split(": ", 1)
                fields[key.strip()] = value.strip()
        if "ID" not in fields or "LATITUD" not in fields or "LONGITUD" not in fields:
            continue

        poi_id = fields["ID"]
        lat = float(fields["LATITUD"])
        lon = float(fields["LONGITUD"])
        parish = fields.get("Parroquia", "")
        description = fields.get("Descripción", "")
        override = POI_OVERRIDES.get(poi_id)

        in_bbox = _in_bbox(lat, lon)
        in_ch = _norm_key(parish) == "centro historico"
        schedule = parse_schedule(fields.get("Horario"))

        if override is not None:
            record = PoiRecord(
                id=poi_id,
                name=fields["Nombre"],
                category_raw=fields.get("Categoría", ""),
                poi_type=override.poi_type,
                parish=parish,
                description=description,
                description_truncated=_is_truncated_dbf(description),
                address=fields.get("Dirección") or None,
                schedule=schedule,
                pets_allowed=_parse_pets(fields.get("Admite mascotas")),
                lat=lat,
                lon=lon,
                in_graph_bbox=in_bbox,
                in_historic_center=in_ch,
                duration_min=override.duration_min,
                duration_source=override.duration_source,
                is_large_museum=override.is_large_museum,
                is_lunch_spot=override.is_lunch_spot,
                price_usd=override.price_usd,
                price_source=override.price_source,
                price_note=override.price_note,
                indoor=override.indoor,
                slope_zone=override.slope_zone,
                wheelchair_recommended=override.wheelchair_recommended,
                duplicate_of=KNOWN_DUPLICATES.get(poi_id),
                aliases=list(override.aliases),
            )
        else:
            is_natural = "natural" in _norm_key(fields.get("Categoría", ""))
            record = PoiRecord(
                id=poi_id,
                name=fields["Nombre"],
                category_raw=fields.get("Categoría", ""),
                poi_type="otro",
                parish=parish,
                description=description,
                description_truncated=_is_truncated_dbf(description),
                address=fields.get("Dirección") or None,
                schedule=schedule,
                pets_allowed=_parse_pets(fields.get("Admite mascotas")),
                lat=lat,
                lon=lon,
                in_graph_bbox=in_bbox,
                in_historic_center=in_ch,
                duration_min=45,
                duration_source="default_tier",
                price_usd=0.0,
                price_source="unlisted",
                indoor=not is_natural,
                duplicate_of=KNOWN_DUPLICATES.get(poi_id),
            )
        records.append(record)

    return records


def save_catalog_json(records: list[PoiRecord], output_path: Path) -> None:
    """Persist enriched catalog as deterministic UTF-8 JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [r.model_dump(mode="json") for r in records]
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_catalog_json(input_path: Path) -> list[PoiRecord]:
    """Load precomputed enriched catalog JSON back into validated PoiRecords."""
    raw = json.loads(input_path.read_text(encoding="utf-8"))
    return [PoiRecord.model_validate(item) for item in raw]
