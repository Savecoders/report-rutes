"""GeoJSON FeatureCollection builder for React-Leaflet visualization."""

from __future__ import annotations

from typing import Any

from ruta_patrimonial.domain.models import ItineraryResult, PoiRecord


def build_itinerary_geojson(
    itinerary: ItineraryResult,
    excluded_lookup: dict[str, PoiRecord] | None = None,
) -> dict[str, Any]:
    """Serialize start point, walk/taxi legs, numbered stops, and optional excluded POIs."""
    features: list[dict[str, Any]] = [
        {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [itinerary.start_lon, itinerary.start_lat],
            },
            "properties": {
                "kind": "start",
                "name": itinerary.start_name,
                "poi_id": itinerary.start_id,
                "time": itinerary.start_time,
            },
        }
    ]

    for idx, seg in enumerate(itinerary.segments):
        if len(seg.coords) < 2:
            continue
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[c[1], c[0]] for c in seg.coords],
                },
                "properties": {
                    "kind": "segment",
                    "segment_index": idx,
                    "from_name": seg.from_name,
                    "to_name": seg.to_name,
                    "travel_mode": seg.travel_mode,
                    "distance_m": seg.distance_m,
                    "travel_min": seg.travel_min,
                },
            }
        )

    for stop in itinerary.stops:
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [stop.lon, stop.lat],
                },
                "properties": {
                    "kind": "lunch" if stop.is_lunch else "stop",
                    "order": stop.order,
                    "poi_id": stop.poi_id,
                    "name": stop.name,
                    "poi_type": stop.poi_type,
                    "arrival_time": stop.arrival_time,
                    "departure_time": stop.departure_time,
                    "visit_min": stop.visit_min,
                    "travel_mode": stop.travel_mode,
                    "travel_min": stop.travel_min,
                    "interest": stop.interest,
                    "entry_cost_usd": stop.entry_cost_usd,
                    "transport_cost_usd": stop.transport_cost_usd,
                    "is_lunch": stop.is_lunch,
                },
            }
        )

    if excluded_lookup:
        for exc in itinerary.excluded:
            poi = excluded_lookup.get(exc.poi_id)
            if poi is None or not poi.in_graph_bbox:
                continue
            features.append(
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Point",
                        "coordinates": [poi.lon, poi.lat],
                    },
                    "properties": {
                        "kind": "excluded",
                        "poi_id": exc.poi_id,
                        "name": exc.name,
                        "interest": exc.interest,
                        "reason_code": exc.reason_code,
                        "reason_text": exc.reason_text,
                    },
                }
            )

    return {"type": "FeatureCollection", "features": features}
