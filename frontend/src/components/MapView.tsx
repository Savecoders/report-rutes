import { Button } from "@usalyt/ui/button";
import { Spinner } from "@usalyt/ui/spinner";
import L from "leaflet";
import { Download, ExternalLink, Eye, EyeOff, LocateFixed, Play } from "lucide-react";
import { useCallback, useEffect, useRef } from "react";
import { DEMO_COMPARE_PRESETS } from "@/data/presets";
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

const COLOR_START = "#0f172a";
const COLOR_WALK = "#1e3a8a";
const COLOR_TAXI = "#b45309";
const COLOR_STOP = "#1d4ed8";
const COLOR_LUNCH = "#b45309";

function createCircleIcon(label: string, bg: string, isLunch = false, active = false): L.DivIcon {
  const classes = [
    "rp-marker-badge",
    isLunch ? "rp-marker-badge--lunch" : "",
    active ? "rp-marker-badge--active" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return L.divIcon({
    className: "",
    html: `<div class="${classes}" style="background:${bg}">${escapeHtml(label)}</div>`,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
    popupAnchor: [0, -14],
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
    html: `<div style="width:10px;height:10px;border-radius:9999px;background:#1e3a8a;opacity:0.42;border:1.5px solid #ffffff;box-shadow:0 1px 2px rgba(15,23,42,0.25);"></div>`,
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
  const stopMarkersRef = useRef<Map<string, { marker: L.Marker; order: string; isLunch: boolean }>>(
    new Map()
  );
  const excludedMarkersRef = useRef<Map<string, L.Marker>>(new Map());
  const boundsRef = useRef<L.LatLngBounds | null>(null);

  const threadId = useSessionStore((s) => s.threadId);
  const itinerary = useSessionStore((s) => s.itinerary);
  const geojson = useSessionStore((s) => s.geojson);
  const catalog = useSessionStore((s) => s.catalog);
  const foliumUrl = useSessionStore((s) => s.foliumUrl);
  const showExcludedOnMap = useSessionStore((s) => s.showExcludedOnMap);
  const hoveredPoiId = useSessionStore((s) => s.hoveredPoiId);
  const isComparing = useSessionStore((s) => s.isComparing);

  const setShowExcludedOnMap = useSessionStore((s) => s.setShowExcludedOnMap);
  const setHoveredPoiId = useSessionStore((s) => s.setHoveredPoiId);
  const openPoiDrawer = useSessionStore((s) => s.openPoiDrawer);
  const runComparePreset = useSessionStore((s) => s.runComparePreset);

  const fitCurrentBounds = useCallback(() => {
    const map = mapRef.current;
    if (!map) return;
    if (boundsRef.current && boundsRef.current.isValid()) {
      map.fitBounds(boundsRef.current, { padding: [38, 38], maxZoom: 16 });
    } else {
      map.setView(QUITO_CENTER, DEFAULT_ZOOM);
    }
  }, []);

  // Initialize Leaflet map once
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

    // Delegate clicks on "Ver ficha completa" buttons inside Leaflet popups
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

    // Keep map tiles aligned when user drags the resizable split handle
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

  // Render faint catalog dots when no itinerary is active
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

  // Render itinerary polylines and numbered markers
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

    // Walk / Taxi segments matching folium_builder.py styling
    for (const seg of itinerary.segments) {
      if (seg.coords.length < 2) continue;
      const isTaxi = seg.travel_mode === "taxi";
      const poly = L.polyline(seg.coords, {
        color: isTaxi ? COLOR_TAXI : COLOR_WALK,
        weight: 5,
        opacity: 0.88,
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

    // Start marker ("I", slate #0f172a)
    const startPopup = `
      <div style="min-width:190px">
        <div style="font-size:11px;color:#57534e;font-weight:600">Punto de inicio</div>
        <strong style="font-size:13.5px;color:#1c212b">${escapeHtml(itinerary.start_name)}</strong>
        <div style="margin-top:4px;color:#57534e">
          ${escapeHtml(itinerary.weekday_name)} ${escapeHtml(itinerary.date_iso)}<br/>
          Salida: <strong style="color:#1c212b">${escapeHtml(itinerary.start_time)}</strong> · Presupuesto: ${itinerary.budget_min} min
        </div>
      </div>
    `;
    L.marker([itinerary.start_lat, itinerary.start_lon], {
      icon: createCircleIcon("I", COLOR_START),
      zIndexOffset: 300,
    })
      .bindTooltip(`Inicio: ${itinerary.start_name} (${itinerary.start_time})`, {
        direction: "top",
        offset: [0, -14],
      })
      .bindPopup(startPopup, { maxWidth: 280 })
      .addTo(layer);

    // Numbered stops (cobalt #1d4ed8, lunch #b45309)
    for (const stop of itinerary.stops) {
      latLngs.push([stop.lat, stop.lon]);
      const bg = stop.is_lunch ? COLOR_LUNCH : COLOR_STOP;
      const orderStr = String(stop.order);
      const marker = L.marker([stop.lat, stop.lon], {
        icon: createCircleIcon(orderStr, bg, stop.is_lunch, false),
        zIndexOffset: stop.is_lunch ? 420 : 400 + stop.order,
      });

      const costText =
        stop.transport_cost_usd > 0
          ? `Entrada: ${formatUsd(stop.entry_cost_usd)} · Taxi: ${formatUsd(stop.transport_cost_usd)}`
          : `Entrada: ${formatUsd(stop.entry_cost_usd)}`;

      const fichaBtn = stop.poi_id.startsWith("ATR-")
        ? `<button type="button" data-open-poi="${escapeHtml(stop.poi_id)}" style="background:#1e3a8a;color:#fff;border:none;border-radius:5px;padding:4px 9px;font-size:11.5px;font-weight:500;cursor:pointer;">Ver ficha (${escapeHtml(stop.poi_id)})</button>`
        : "";

      const popupHtml = `
        <div style="min-width:220px">
          <div style="font-size:11px;color:${stop.is_lunch ? "#b45309" : "#1e3a8a"};font-weight:600">
            Parada ${stop.order}${stop.is_lunch ? " · Almuerzo" : ""}
          </div>
          <strong style="font-size:14px;color:#1c212b;display:block;margin-top:1px">${escapeHtml(stop.name)}</strong>
          <div style="margin-top:5px;color:#44403c;font-variant-numeric:tabular-nums">
            Horario: <strong>${escapeHtml(stop.arrival_time)} – ${escapeHtml(stop.departure_time)}</strong> (${stop.visit_min} min)<br/>
            Traslado: ${stop.travel_mode === "taxi" ? "Taxi" : "A pie"} (${stop.travel_min.toFixed(1)} min)<br/>
            Interés: ${stop.interest.toFixed(2)} · ${costText}
          </div>
          <div style="margin-top:8px;display:flex;align-items:center;gap:10px;flex-wrap:wrap">
            ${fichaBtn}
            <a href="${googleMapsUrl(stop.lat, stop.lon)}" target="_blank" rel="noopener noreferrer" style="color:#1e3a8a;font-size:11.5px;text-decoration:underline">Google Maps</a>
          </div>
        </div>
      `;

      marker.bindTooltip(
        `${stop.order}. ${stop.name} (${stop.arrival_time}–${stop.departure_time})`,
        {
          direction: "top",
          offset: [0, -14],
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
      });
    }

    const bounds = L.latLngBounds(latLngs);
    boundsRef.current = bounds;
    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [38, 38], maxZoom: 16 });
    }
  }, [itinerary, openPoiDrawer, setHoveredPoiId]);

  // Render toggleable excluded-POI dots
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
          <div style="font-size:11px;color:#57534e;font-weight:600">Descartado · ${escapeHtml(pt.reason_label)}</div>
          <strong style="font-size:13px;color:#1c212b">${escapeHtml(pt.name)}</strong>
          <p style="margin:4px 0 6px;color:#57534e;font-size:12px">${escapeHtml(pt.reason_text)}</p>
          <button type="button" data-open-poi="${escapeHtml(pt.poi_id)}" style="background:#efebe2;color:#1c212b;border:1px solid #cfc9bc;border-radius:5px;padding:3px 8px;font-size:11.5px;font-weight:500;cursor:pointer;">Ver ficha (${escapeHtml(pt.poi_id)})</button>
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

  // Sync hovered POI scale highlight without re-fitting bounds
  useEffect(() => {
    for (const [poiId, info] of stopMarkersRef.current.entries()) {
      const isHovered = hoveredPoiId === poiId;
      info.marker.setIcon(
        createCircleIcon(
          info.order,
          info.isLunch ? COLOR_LUNCH : COLOR_STOP,
          info.isLunch,
          isHovered
        )
      );
      info.marker.setZIndexOffset(isHovered ? 800 : info.isLunch ? 420 : 400);
    }

    for (const [poiId, marker] of excludedMarkersRef.current.entries()) {
      marker.setIcon(createExcludedIcon(hoveredPoiId === poiId));
    }
  }, [hoveredPoiId]);

  const viewFoliumHref = foliumUrl ?? (itinerary ? buildFoliumUrl(threadId, false) : null);
  const downloadFoliumHref = viewFoliumHref
    ? `${viewFoliumHref}${viewFoliumHref.includes("?") ? "&" : "?"}download=true`
    : null;
  const hasTaxiLeg = itinerary?.segments.some((s) => s.travel_mode === "taxi") ?? false;

  return (
    <div className="leaflet-host-isolated relative h-full min-h-[260px] w-full overflow-hidden border-b border-border bg-[#ebe7de]">
      <div ref={containerRef} className="h-full w-full" aria-label="Mapa interactivo de Quito" />

      {/* Top floating bar: legend + excluded toggle + Folium actions */}
      <div className="pointer-events-none absolute inset-x-3 top-3 z-[450] flex flex-wrap items-center justify-between gap-2">
        <div className="pointer-events-auto flex flex-wrap items-center gap-3 rounded-md border border-border bg-white/95 px-3 py-1.5 text-[11.5px] text-heritage-ink shadow-sm backdrop-blur-xs">
          {itinerary ? (
            <>
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-colonial-slate text-[9.5px] font-bold text-white">
                  I
                </span>
                Inicio
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-colonial-cobalt-mid" />
                Paradas ({itinerary.stops.filter((s) => !s.is_lunch).length})
              </span>
              {itinerary.lunch_scheduled && (
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-colonial-ochre" />
                  Almuerzo
                </span>
              )}
              {hasTaxiLeg && (
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-0 w-4 border-t-2 border-dashed border-colonial-ochre" />
                  Taxi Panecillo
                </span>
              )}
              {itinerary.excluded.length > 0 && showExcludedOnMap && (
                <span className="inline-flex items-center gap-1.5 text-heritage-muted">
                  <span className="h-2 w-2 rounded-full bg-[#78716c]" />
                  Descartados
                </span>
              )}
            </>
          ) : (
            <span className="text-heritage-muted">
              Cobertura peatonal:{" "}
              <strong className="text-heritage-ink">{catalog.length || 48} atractivos</strong>{" "}
              (OpenStreetMap)
            </span>
          )}
        </div>

        <div className="pointer-events-auto flex flex-wrap items-center gap-1.5">
          {itinerary && itinerary.excluded.length > 0 && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setShowExcludedOnMap(!showExcludedOnMap)}
              className="h-8 gap-1.5 bg-white/95 text-[11.5px] shadow-sm backdrop-blur-xs"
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
              className="h-8 w-8 bg-white/95 shadow-sm backdrop-blur-xs"
            >
              <LocateFixed className="h-3.5 w-3.5" />
            </Button>
          )}

          {viewFoliumHref && (
            <a
              href={viewFoliumHref}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-white/95 px-2.5 text-[11.5px] font-medium text-colonial-cobalt shadow-sm backdrop-blur-xs transition-colors hover:bg-colonial-cobalt-soft"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              <span>Ver Folium HTML</span>
            </a>
          )}

          {downloadFoliumHref && (
            <a
              href={downloadFoliumHref}
              download={`ruta_patrimonial_${threadId}.html`}
              className="inline-flex h-8 items-center gap-1.5 rounded-md bg-colonial-cobalt px-2.5 text-[11.5px] font-medium text-white shadow-sm transition-colors hover:bg-colonial-cobalt/90"
            >
              <Download className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Descargar Folium</span>
            </a>
          )}
        </div>
      </div>

      {/* Empty-state overlay inviting immediate offline deterministic exploration */}
      {!itinerary && (
        <div className="pointer-events-none absolute inset-x-4 bottom-4 z-[440] flex justify-start">
          <div className="pointer-events-auto max-w-md rounded-lg border border-border bg-white/95 p-3.5 shadow-md backdrop-blur-xs">
            <p className="text-[13px] font-semibold text-heritage-ink">
              Explora una ruta real ahora mismo
            </p>
            <p className="mt-0.5 text-[12px] leading-relaxed text-heritage-muted">
              Ejecuta los tres solvers OPTW sobre el grafo peatonal del Centro Histórico sin
              necesidad de API key, o pulsa cualquier punto azul para abrir su ficha.
            </p>
            <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
              <Button
                type="button"
                size="sm"
                disabled={isComparing}
                onClick={() => void runComparePreset("wednesday-classic")}
                className="gap-1.5 text-[12px]"
              >
                {isComparing ? (
                  <Spinner size="sm" className="h-3.5 w-3.5" />
                ) : (
                  <Play className="h-3.5 w-3.5" />
                )}
                Simular escenario demo (sin API key)
              </Button>
              {DEMO_COMPARE_PRESETS.slice(1, 3).map((preset) => (
                <Button
                  key={preset.id}
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={isComparing}
                  onClick={() => void runComparePreset(preset.id)}
                  className="text-[11.5px]"
                >
                  {preset.shortLabel}
                </Button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
