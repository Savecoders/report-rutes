"""Mandatory Folium HTML map exporter with numbered stops, hours, and ficha links."""

from __future__ import annotations

import html as html_lib
from pathlib import Path

import folium

from ruta_patrimonial.domain.models import ItineraryResult

_COLOR_START = "#0f172a"
_COLOR_WALK = "#1e3a8a"
_COLOR_TAXI = "#b45309"
_COLOR_STOP = "#1d4ed8"
_COLOR_LUNCH = "#b45309"


def _circle_badge(label: str, bg: str) -> folium.DivIcon:
    return folium.DivIcon(
        html=(
            f"<div style='background:{bg};color:#ffffff;border:2px solid #ffffff;"
            f"border-radius:50%;width:28px;height:28px;line-height:24px;"
            f"text-align:center;font-weight:700;font-size:12px;"
            f"box-shadow:0 2px 6px rgba(15,23,42,0.35);font-family:system-ui,sans-serif;'>"
            f"{html_lib.escape(label)}</div>"
        ),
        icon_size=(28, 28),
        icon_anchor=(14, 14),
    )


def build_folium_html(
    itinerary: ItineraryResult,
    output_path: Path | None = None,
    api_base_url: str = "/api",
) -> str:
    """Render an interactive Folium map (OSM tiles, no API key) and optionally save to disk."""
    m = folium.Map(
        location=[itinerary.start_lat, itinerary.start_lon],
        zoom_start=15,
        tiles="OpenStreetMap",
    )

    # Start marker
    start_popup = (
        f"<div style='font-family:system-ui,sans-serif;min-width:190px'>"
        f"<strong>Inicio: {html_lib.escape(itinerary.start_name)}</strong><br/>"
        f"Fecha: {html_lib.escape(itinerary.date_iso)} ({html_lib.escape(itinerary.weekday_name)})<br/>"
        f"Salida: {html_lib.escape(itinerary.start_time)}<br/>"
        f"Presupuesto: {itinerary.budget_min} min"
        f"</div>"
    )
    folium.Marker(
        location=[itinerary.start_lat, itinerary.start_lon],
        tooltip=f"Inicio: {itinerary.start_name} ({itinerary.start_time})",
        popup=folium.Popup(start_popup, max_width=280),
        icon=_circle_badge("I", _COLOR_START),
    ).add_to(m)

    # Route polylines split by walk vs. taxi
    for seg in itinerary.segments:
        if len(seg.coords) < 2:
            continue
        is_taxi = seg.travel_mode == "taxi"
        folium.PolyLine(
            locations=seg.coords,
            color=_COLOR_TAXI if is_taxi else _COLOR_WALK,
            weight=5,
            opacity=0.88,
            dash_array="8 8" if is_taxi else None,
            tooltip=(
                f"{'Taxi' if is_taxi else 'A pie'}: {seg.from_name} → {seg.to_name} "
                f"({seg.travel_min:.1f} min, {seg.distance_m:.0f} m)"
            ),
        ).add_to(m)

    # Numbered stop markers with time window, ficha link, and API-free Google Maps link
    all_points: list[list[float]] = [[itinerary.start_lat, itinerary.start_lon]]
    base = api_base_url.rstrip("/")

    for stop in itinerary.stops:
        all_points.append([stop.lat, stop.lon])
        gmaps_url = f"https://www.google.com/maps?q={stop.lat:.6f},{stop.lon:.6f}"
        ficha_link = (
            f"<a href='{base}/pois/{html_lib.escape(stop.poi_id)}' target='_blank' "
            f"style='color:#1d4ed8;text-decoration:underline'>Ver ficha ({html_lib.escape(stop.poi_id)})</a> · "
            if stop.poi_id.startswith("ATR-")
            else ""
        )
        cost_line = f"Entrada: USD {stop.entry_cost_usd:.2f}"
        if stop.transport_cost_usd > 0:
            cost_line += f" | Taxi: USD {stop.transport_cost_usd:.2f}"

        popup_html = (
            f"<div style='font-family:system-ui,sans-serif;min-width:220px;line-height:1.4'>"
            f"<div style='font-size:11px;color:#64748b;text-transform:uppercase'>"
            f"Parada {stop.order}{' · Almuerzo' if stop.is_lunch else ''}</div>"
            f"<strong style='font-size:14px'>{html_lib.escape(stop.name)}</strong><br/>"
            f"<span>Horario: <b>{html_lib.escape(stop.arrival_time)} – {html_lib.escape(stop.departure_time)}</b> "
            f"({stop.visit_min} min)</span><br/>"
            f"<span>Traslado: {'Taxi' if stop.travel_mode == 'taxi' else 'A pie'} "
            f"({stop.travel_min:.1f} min)</span><br/>"
            f"<span>Interés: {stop.interest:.2f} | {cost_line}</span><br/>"
            f"<div style='margin-top:6px;font-size:12px'>"
            f"{ficha_link}"
            f"<a href='{gmaps_url}' target='_blank' rel='noopener' "
            f"style='color:#0f766e;text-decoration:underline'>Abrir en Google Maps</a>"
            f"</div></div>"
        )
        folium.Marker(
            location=[stop.lat, stop.lon],
            tooltip=f"{stop.order}. {stop.name} ({stop.arrival_time}–{stop.departure_time})",
            popup=folium.Popup(popup_html, max_width=320),
            icon=_circle_badge(str(stop.order), _COLOR_LUNCH if stop.is_lunch else _COLOR_STOP),
        ).add_to(m)

    if len(all_points) > 1:
        m.fit_bounds(all_points, padding=(30, 30))

    rendered = m.get_root().render()
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered, encoding="utf-8")
    return rendered
