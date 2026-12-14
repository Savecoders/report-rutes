import { Button, buttonVariants } from "@usalyt/ui/button";
import { Card, CardContent } from "@usalyt/ui/card";
import L from "leaflet";
import { Download, ExternalLink, Eye, EyeOff, LocateFixed } from "lucide-react";
import { useCallback, useEffect, useRef } from "react";
import { buildFoliumUrl } from "@/lib/api";
import {
  escapeHtml,
  EXCLUSION_REASON_META,
  formatUsd,
  getPoiTypeLabel,
  googleMapsUrl,
} from "@/lib/format";
import { useSessionStore } from "@/store/useSessionStore";
import type { GeoJsonExcludedProps } from "@/types/api";

const QUITO_CENTER: [number, number] = [-0.220164, -78.512327];
const DEFAULT_ZOOM = 15;

function coordKey(lat: number, lon: number): string {
  return `${lat.toFixed(5)},${lon.toFixed(5)}`;
}

function computeOverlapOffsets(
  points: ReadonlyArray<{ lat: number; lon: number }>
): Array<[number, number]> {
  const groups = new Map<string, number[]>();
  points.forEach((pt, idx) => {
    const key = coordKey(pt.lat, pt.lon);
    const list = groups.get(key);
    if (list) list.push(idx);
    else groups.set(key, [idx]);
  });

  const offsets: Array<[number, number]> = points.map(() => [0, 0]);
  for (const indices of groups.values()) {
    const n = indices.length;
    if (n === 2) {
      offsets[indices[0]] = [-18, 0];
      offsets[indices[1]] = [18, 0];
    } else if (n > 2) {
      const radius = 20;
      indices.forEach((ptIdx, k) => {
        const angle = (2 * Math.PI * k) / n - Math.PI / 2;
        offsets[ptIdx] = [Math.round(radius * Math.cos(angle)), Math.round(radius * Math.sin(angle))];
      });
    }
  }
  return offsets;
}

function createCircleIcon(
  label: string,
  bgCss: string,
  isLunch = false,
  active = false,
  offset: [number, number] = [0, 0]
): L.DivIcon {
  const isStart = label === "I";
  const startSymbol =
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="M5 21V4m0 1c4-4 8 4 14 0v10c-6 4-10-4-14 0"/></svg>';
  const size = isStart ? 38 : 28;
  const classes = [
    "rp-marker-badge",
    isStart ? "rp-marker-badge--start" : "",
    isLunch ? "rp-marker-badge--lunch" : "",
    active ? "rp-marker-badge--active" : "",
  ]
    .filter(Boolean)
    .join(" ");

  const [dx, dy] = offset;
  return L.divIcon({
    className: "",
    html: `<div class="${classes}" style="background:${bgCss}">${isStart ? startSymbol : escapeHtml(label)}</div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2 - dx, size / 2 - dy],
    popupAnchor: [dx, dy - size / 2],
  });
}

function createExcludedIcon(active = false): L.DivIcon {
  return L.divIcon({
    className: "",
    html: `<div class="rp-marker-excluded${active ? " rp-marker-excluded--active" : ""}"></div>`,
    iconSize: [12, 12],
    iconAnchor: [6, 6],
    popupAnchor: [0, -8],
  });
}

function createCatalogDotIcon(): L.DivIcon {
  return L.divIcon({
    className: "",
    html: `<div class="rp-marker-catalog"></div>`,
    iconSize: [10, 10],
    iconAnchor: [5, 5],
    popupAnchor: [0, -6],
  });
}

export function MapView() {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const routeLayerRef = useRef<L.LayerGroup | null>(null);
  const excludedLayerRef = useRef<L.LayerGroup | null>(null);
  const catalogLayerRef = useRef<L.LayerGroup | null>(null);
  const stopMarkersRef = useRef<
    Map<string, { marker: L.Marker; order: string; isLunch: boolean; offset: [number, number] }>
  >(new Map());
  const excludedMarkersRef = useRef<Map<string, L.Marker>>(new Map());
  const boundsRef = useRef<L.LatLngBounds | null>(null);

  const threadId = useSessionStore((s) => s.threadId);
  const itinerary = useSessionStore((s) => s.itinerary);
  const geojson = useSessionStore((s) => s.geojson);
  const catalog = useSessionStore((s) => s.catalog);
  const foliumUrl = useSessionStore((s) => s.foliumUrl);
  const showExcludedOnMap = useSessionStore((s) => s.showExcludedOnMap);
  const hoveredPoiId = useSessionStore((s) => s.hoveredPoiId);

  const setShowExcludedOnMap = useSessionStore((s) => s.setShowExcludedOnMap);
  const selectedPoiId = useSessionStore((s) => s.selectedPoiId);
  const setHoveredPoiId = useSessionStore((s) => s.setHoveredPoiId);
  const openPoiDrawer = useSessionStore((s) => s.openPoiDrawer);

  const fitCurrentBounds = useCallback(() => {
    const map = mapRef.current;
    if (!map) return;
    if (boundsRef.current && boundsRef.current.isValid()) {
      map.fitBounds(boundsRef.current, { padding: [38, 38], maxZoom: 16 });
    } else {
      map.setView(QUITO_CENTER, DEFAULT_ZOOM);
    }
  }, []);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || mapRef.current) return;

    const map = L.map(el, {
      center: QUITO_CENTER,
      zoom: DEFAULT_ZOOM,
      zoomControl: false,
    });

    L.control.zoom({ position: "bottomright" }).addTo(map);

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>',
      maxZoom: 19,
    }).addTo(map);

    catalogLayerRef.current = L.layerGroup().addTo(map);
    excludedLayerRef.current = L.layerGroup().addTo(map);
    routeLayerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    const onPopupButtonClick = (evt: MouseEvent) => {
      const target = evt.target as HTMLElement | null;
      const btn = target?.closest<HTMLButtonElement>("[data-open-poi]");
      if (btn) {
        const poiId = btn.getAttribute("data-open-poi");
        if (poiId) {
          void useSessionStore.getState().openPoiDrawer(poiId);
        }
      }
    };
    el.addEventListener("click", onPopupButtonClick);

    const observer = new ResizeObserver(() => {
      map.invalidateSize({ pan: false });
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      el.removeEventListener("click", onPopupButtonClick);
      map.remove();
      mapRef.current = null;
      routeLayerRef.current = null;
      excludedLayerRef.current = null;
      catalogLayerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const layer = catalogLayerRef.current;
    if (!layer) return;
    layer.clearLayers();

    if (itinerary || catalog.length === 0) return;

    for (const poi of catalog) {
      const marker = L.marker([poi.lat, poi.lon], {
        icon: createCatalogDotIcon(),
      });
      marker.bindTooltip(`${poi.name} (${getPoiTypeLabel(poi.poi_type)})`, {
        direction: "top",
        offset: [0, -6],
      });
      marker.on("click", () => {
        void openPoiDrawer(poi.id);
      });
      marker.addTo(layer);
    }
  }, [catalog, itinerary, openPoiDrawer]);

  useEffect(() => {
    const map = mapRef.current;
    const layer = routeLayerRef.current;
    if (!map || !layer) return;

    layer.clearLayers();
    stopMarkersRef.current.clear();

    if (!itinerary) {
      boundsRef.current = null;
      return;
    }

    const latLngs: L.LatLngExpression[] = [[itinerary.start_lat, itinerary.start_lon]];

    for (const seg of itinerary.segments) {
      if (seg.coords.length < 2) continue;
      const isTaxi = seg.travel_mode === "taxi";
      L.polyline(seg.coords, {
        color: "var(--atlas-ink)",
        weight: 8,
        interactive: false,
        dashArray: isTaxi ? "8 8" : undefined,
      }).addTo(layer);
      const poly = L.polyline(seg.coords, {
        color: isTaxi ? "var(--atlas-cloud)" : "var(--atlas-route)",
        weight: 5,
        opacity: 1,
        dashArray: isTaxi ? "8 8" : undefined,
      });
      poly.bindTooltip(
        `${isTaxi ? "Taxi" : "A pie"}: ${seg.from_name} a ${seg.to_name} (${seg.travel_min.toFixed(1)} min, ${Math.round(seg.distance_m)} m)`,
        { sticky: true }
      );
      poly.addTo(layer);
      for (const c of seg.coords) {
        latLngs.push([c[0], c[1]]);
      }
    }

    const startPopup = `
      <div style="min-width:190px">
        <div style="font-size:11px;color:var(--color-muted-foreground);font-weight:600">Punto de inicio</div>
        <strong style="font-size:13.5px;color:var(--color-foreground)">${escapeHtml(itinerary.start_name)}</strong>
        <div style="margin-top:4px;color:var(--color-muted-foreground)">
          ${escapeHtml(itinerary.weekday_name)} ${escapeHtml(itinerary.date_iso)}<br/>
          Salida: <strong style="color:var(--color-foreground)">${escapeHtml(itinerary.start_time)}</strong> · Presupuesto: ${itinerary.budget_min} min
        </div>
      </div>
    `;
    const markerOffsets = computeOverlapOffsets([
      { lat: itinerary.start_lat, lon: itinerary.start_lon },
      ...itinerary.stops.map((s) => ({ lat: s.lat, lon: s.lon })),
    ]);
    const startOffset = markerOffsets[0];

    L.marker([itinerary.start_lat, itinerary.start_lon], {
      icon: createCircleIcon("I", "var(--atlas-white)", false, false, startOffset),
      alt: `Inicio: ${itinerary.start_name}`,
      zIndexOffset: 900,
    })
      .bindTooltip("Inicio", {
        direction: "top",
        offset: [startOffset[0], startOffset[1] - 21],
        permanent: true,
        className: "atlas-start-tooltip",
      })
      .bindPopup(startPopup, { maxWidth: 280 })
      .addTo(layer);

    for (let stopIdx = 0; stopIdx < itinerary.stops.length; stopIdx += 1) {
      const stop = itinerary.stops[stopIdx];
      const stopOffset = markerOffsets[stopIdx + 1];
      latLngs.push([stop.lat, stop.lon]);
      const bgCss = stop.is_lunch ? "var(--color-amber-signal)" : "var(--atlas-route)";
      const orderStr = String(stop.order);
      const marker = L.marker([stop.lat, stop.lon], {
        icon: createCircleIcon(orderStr, bgCss, stop.is_lunch, false, stopOffset),
        alt: `Parada ${stop.order}: ${stop.name}`,
        zIndexOffset: stop.is_lunch ? 420 : 400 + stop.order,
      });

      const costText =
        stop.transport_cost_usd > 0
          ? `Entrada: ${formatUsd(stop.entry_cost_usd)} · Taxi: ${formatUsd(stop.transport_cost_usd)}`
          : `Entrada: ${formatUsd(stop.entry_cost_usd)}`;

      const fichaBtn = stop.poi_id.startsWith("ATR-")
        ? `<button type="button" data-open-poi="${escapeHtml(stop.poi_id)}" class="rp-popup-btn">Ver ficha (${escapeHtml(stop.poi_id)})</button>`
        : "";

      const popupHtml = `
        <div style="min-width:220px">
          <div style="font-size:11px;color:${stop.is_lunch ? "var(--color-amber-signal-foreground)" : "var(--color-primary)"};font-weight:600">
            Parada ${stop.order}${stop.is_lunch ? " · Almuerzo" : ""}
          </div>
          <strong style="font-size:14px;color:var(--color-foreground);display:block;margin-top:1px">${escapeHtml(stop.name)}</strong>
          <div style="margin-top:5px;color:var(--color-muted-foreground);font-variant-numeric:tabular-nums">
            Horario: <strong style="color:var(--color-foreground)">${escapeHtml(stop.arrival_time)} – ${escapeHtml(stop.departure_time)}</strong> (${stop.visit_min} min)<br/>
            Traslado: ${stop.travel_mode === "taxi" ? "Taxi" : "A pie"} (${stop.travel_min.toFixed(1)} min)<br/>
            Interés: ${stop.interest.toFixed(2)} · ${costText}
          </div>
          <div style="margin-top:8px;display:flex;align-items:center;gap:10px;flex-wrap:wrap">
            ${fichaBtn}
            <a href="${googleMapsUrl(stop.lat, stop.lon)}" target="_blank" rel="noopener noreferrer" class="rp-popup-link">Google Maps</a>
          </div>
        </div>
      `;

      marker.bindTooltip(
        `${stop.order}. ${stop.name} (${stop.arrival_time}–${stop.departure_time})`,
        {
          direction: "top",
          offset: [stopOffset[0], stopOffset[1] - 14],
        }
      );
      marker.bindPopup(popupHtml, { maxWidth: 310 });
      marker.on("mouseover", () => setHoveredPoiId(stop.poi_id));
      marker.on("mouseout", () => setHoveredPoiId(null));
      marker.on("dblclick", () => {
        if (stop.poi_id.startsWith("ATR-")) {
          void openPoiDrawer(stop.poi_id);
        }
      });

      marker.addTo(layer);
      stopMarkersRef.current.set(stop.poi_id, {
        marker,
        order: orderStr,
        isLunch: stop.is_lunch,
        offset: stopOffset,
      });
    }

    const bounds = L.latLngBounds(latLngs);
    boundsRef.current = bounds;
    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [38, 38], maxZoom: 16 });
    }
  }, [itinerary, openPoiDrawer, setHoveredPoiId]);

  useEffect(() => {
    const layer = excludedLayerRef.current;
    if (!layer) return;
    layer.clearLayers();
    excludedMarkersRef.current.clear();

    if (!itinerary || !showExcludedOnMap) return;

    const excludedFeatures =
      geojson?.features.filter(
        (
          f
        ): f is typeof f & {
          geometry: { type: "Point"; coordinates: [number, number] };
          properties: GeoJsonExcludedProps;
        } => f.geometry.type === "Point" && f.properties.kind === "excluded"
      ) ?? [];

    const catalogById = new Map(catalog.map((p) => [p.id, p]));

    const points: Array<{
      poi_id: string;
      name: string;
      lat: number;
      lon: number;
      interest: number;
      reason_label: string;
      reason_text: string;
    }> =
      excludedFeatures.length > 0
        ? excludedFeatures.map((f) => ({
            poi_id: f.properties.poi_id,
            name: f.properties.name,
            lat: f.geometry.coordinates[1],
            lon: f.geometry.coordinates[0],
            interest: f.properties.interest,
            reason_label:
              EXCLUSION_REASON_META[f.properties.reason_code]?.label ?? f.properties.reason_code,
            reason_text: f.properties.reason_text,
          }))
        : itinerary.excluded.flatMap((exc) => {
            const p = catalogById.get(exc.poi_id);
            if (!p) return [];
            return [
              {
                poi_id: exc.poi_id,
                name: exc.name,
                lat: p.lat,
                lon: p.lon,
                interest: exc.interest,
                reason_label: EXCLUSION_REASON_META[exc.reason_code]?.label ?? exc.reason_code,
                reason_text: exc.reason_text,
              },
            ];
          });

    for (const pt of points) {
      const marker = L.marker([pt.lat, pt.lon], {
        icon: createExcludedIcon(false),
        zIndexOffset: 100,
      });
      marker.bindTooltip(`Descartado: ${pt.name} (${pt.reason_label})`, {
        direction: "top",
        offset: [0, -8],
      });
      marker.bindPopup(
        `
        <div style="min-width:200px">
          <div style="font-size:11px;color:var(--color-muted-foreground);font-weight:600">Descartado · ${escapeHtml(pt.reason_label)}</div>
          <strong style="font-size:13px;color:var(--color-foreground)">${escapeHtml(pt.name)}</strong>
          <p style="margin:4px 0 6px;color:var(--color-muted-foreground);font-size:12px">${escapeHtml(pt.reason_text)}</p>
          <button type="button" data-open-poi="${escapeHtml(pt.poi_id)}" class="rp-popup-btn rp-popup-btn--secondary">Ver ficha (${escapeHtml(pt.poi_id)})</button>
        </div>
      `,
        { maxWidth: 270 }
      );
      marker.on("mouseover", () => setHoveredPoiId(pt.poi_id));
      marker.on("mouseout", () => setHoveredPoiId(null));
      marker.addTo(layer);
      excludedMarkersRef.current.set(pt.poi_id, marker);
    }
  }, [catalog, geojson, itinerary, setHoveredPoiId, showExcludedOnMap]);

  useEffect(() => {
    for (const [poiId, info] of stopMarkersRef.current.entries()) {
      const isHovered = hoveredPoiId === poiId || selectedPoiId === poiId;
      info.marker.setIcon(
        createCircleIcon(
          info.order,
          info.isLunch ? "var(--color-amber-signal)" : "var(--atlas-route)",
          info.isLunch,
          isHovered,
          info.offset
        )
      );
      info.marker.setZIndexOffset(isHovered ? 800 : info.isLunch ? 420 : 400);
    }

    for (const [poiId, marker] of excludedMarkersRef.current.entries()) {
      marker.setIcon(createExcludedIcon(hoveredPoiId === poiId));
    }
  }, [hoveredPoiId, selectedPoiId]);

  const viewFoliumHref = foliumUrl ?? (itinerary ? buildFoliumUrl(threadId, false) : null);
  const downloadFoliumHref = viewFoliumHref
    ? `${viewFoliumHref}${viewFoliumHref.includes("?") ? "&" : "?"}download=true`
    : null;
  const hasTaxiLeg = itinerary?.segments.some((s) => s.travel_mode === "taxi") ?? false;

  return (
    <div className="leaflet-host-isolated relative h-full min-h-0 w-full overflow-hidden border-b border-border bg-muted">
      <div ref={containerRef} className="h-full w-full" aria-label="Mapa interactivo de Quito" />

      <div className="pointer-events-none absolute inset-x-3 top-3 z-[450] flex flex-wrap items-center justify-between gap-2">
        <Card className="atlas-map-legend pointer-events-auto">
          <CardContent className="flex flex-wrap items-center gap-3 px-3 py-1.5 text-[11.5px] text-foreground">
            {itinerary ? (
              <>
                <span className="inline-flex items-center gap-1.5">
                  <span className="atlas-start-symbol" aria-hidden>
                    ⚑
                  </span>
                  Inicio
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="atlas-route-dot h-2.5 w-2.5 rounded-full" />
                  Paradas ({itinerary.stops.filter((s) => !s.is_lunch).length})
                </span>
                {itinerary.lunch_scheduled && (
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-amber-signal" />
                    Almuerzo
                  </span>
                )}
                {hasTaxiLeg && (
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-0 w-4 border-t-2 border-dashed border-amber-signal" />
                    Taxi Panecillo
                  </span>
                )}
                {itinerary.excluded.length > 0 && showExcludedOnMap && (
                  <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                    <span className="h-2 w-2 rounded-full border border-muted-foreground" />
                    Descartados
                  </span>
                )}
              </>
            ) : (
              <span className="text-muted-foreground">
                Cobertura peatonal:{" "}
                <strong className="text-foreground">{catalog.length || 48} atractivos</strong>{" "}
                (OpenStreetMap)
              </span>
            )}
          </CardContent>
        </Card>

        <div className="pointer-events-auto flex flex-wrap items-center gap-1.5">
          {itinerary && itinerary.excluded.length > 0 && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              aria-label={showExcludedOnMap ? "Ocultar descartados" : "Ver descartados"}
              aria-pressed={showExcludedOnMap}
              onClick={() => setShowExcludedOnMap(!showExcludedOnMap)}
              className="gap-1.5 bg-card/95 shadow-sm backdrop-blur-xs"
            >
              {showExcludedOnMap ? (
                <EyeOff className="h-3.5 w-3.5" />
              ) : (
                <Eye className="h-3.5 w-3.5" />
              )}
              <span className="hidden sm:inline">
                {showExcludedOnMap ? "Ocultar descartados" : "Ver descartados"}
              </span>
            </Button>
          )}

          {itinerary && (
            <Button
              type="button"
              size="icon"
              variant="outline"
              onClick={fitCurrentBounds}
              title="Centrar recorrido en el mapa"
              aria-label="Centrar recorrido"
              className="h-8 w-8 bg-card/95 shadow-sm backdrop-blur-xs"
            >
              <LocateFixed className="h-3.5 w-3.5" />
            </Button>
          )}

          {viewFoliumHref && downloadFoliumHref && (
            <details className="atlas-export">
              <summary>
                <Download aria-hidden className="h-4 w-4" /> Exportar
              </summary>
              <div>
                <a
                  href={viewFoliumHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={buttonVariants({ variant: "ghost", size: "sm" })}
                >
                  <ExternalLink aria-hidden className="h-4 w-4" /> Abrir mapa HTML
                </a>
                <a
                  href={downloadFoliumHref}
                  download={`ruta_patrimonial_${threadId}.html`}
                  className={buttonVariants({ variant: "ghost", size: "sm" })}
                >
                  <Download aria-hidden className="h-4 w-4" /> Descargar mapa HTML
                </a>
              </div>
            </details>
          )}
        </div>
      </div>

      {!itinerary && catalog.length > 0 && (
        <p className="pointer-events-none absolute bottom-4 left-4 z-[440] max-w-[65%] rounded-md border border-border bg-card px-2.5 py-1.5 text-xs text-foreground shadow-sm">
          Selecciona un lugar en el mapa para consultar su ficha.
        </p>
      )}
    </div>
  );
}
