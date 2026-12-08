import { Alert, AlertDescription, AlertTitle } from "@usalyt/ui/alert";
import { Badge } from "@usalyt/ui/badge";
import { Button } from "@usalyt/ui/button";
import { Card } from "@usalyt/ui/card";
import { Spinner } from "@usalyt/ui/spinner";
import {
  Timeline,
  TimelineConnector,
  TimelineContent,
  TimelineDescription,
  TimelineHeader,
  TimelineIcon,
  TimelineItem,
  TimelineTime,
  TimelineTitle,
} from "@usalyt/ui/timeline";
import {
  AlertTriangle,
  ArrowRightLeft,
  Car,
  Clock,
  Footprints,
  Info,
  Play,
  Sparkles,
  Ticket,
  Utensils,
} from "lucide-react";
import { formatKm, formatMinutes, formatUsd, getPoiTypeLabel } from "@/lib/format";
import { useSessionStore } from "@/store/useSessionStore";

const SOLVER_SHORT_LABELS: Record<string, string> = {
  greedy: "Voraz",
  branch_and_bound: "Branch-and-Bound exacto",
  ortools: "OR-Tools",
};

export function ItineraryTimeline() {
  const itinerary = useSessionStore((s) => s.itinerary);
  const hoveredPoiId = useSessionStore((s) => s.hoveredPoiId);
  const isComparing = useSessionStore((s) => s.isComparing);
  const setHoveredPoiId = useSessionStore((s) => s.setHoveredPoiId);
  const openPoiDrawer = useSessionStore((s) => s.openPoiDrawer);
  const runComparePreset = useSessionStore((s) => s.runComparePreset);

  if (!itinerary) {
    return (
      <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed border-border bg-white p-5">
        <div className="space-y-1">
          <h3 className="text-[14px] font-semibold text-heritage-ink">
            Sin itinerario calculado todavía
          </h3>
          <p className="max-w-[58ch] text-[12.5px] leading-relaxed text-heritage-muted">
            Solicita una ruta en el chat o ejecuta un escenario determinista para inspeccionar
            horarios de llegada, costos desglosados de entradas y taxi, y alertas de cierre.
          </p>
        </div>
        <Button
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
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Compact metadata line */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-heritage-muted">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium text-heritage-ink">
            {itinerary.weekday_name}, {itinerary.date_iso}
          </span>
          <span>·</span>
          <span className="tabular-nums">
            {itinerary.start_time} – {itinerary.end_time}
          </span>
          <span>·</span>
          <span>Inicio: {itinerary.start_name}</span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge variant="cobalt" className="text-[11px]">
            {SOLVER_SHORT_LABELS[itinerary.solver] ?? itinerary.solver}
          </Badge>
          {itinerary.wheelchair_mode && (
            <Badge variant="outline" className="text-[11px]">
              Silla de ruedas
            </Badge>
          )}
          {itinerary.rain_mode && (
            <Badge variant="signal-teal" className="text-[11px]">
              Modo lluvia
            </Badge>
          )}
        </div>
      </div>

      {/* KPI Strip — exact separation of Entradas vs Taxi */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-5">
        <Card className="border-border bg-white p-2.5 shadow-none">
          <div className="flex items-center gap-1.5 text-[11px] text-heritage-muted">
            <Sparkles className="h-3.5 w-3.5 text-colonial-cobalt" />
            <span>Interés total</span>
          </div>
          <p className="mt-1 tabular-nums text-[17px] font-semibold text-heritage-ink">
            {itinerary.total_interest.toFixed(2)}
          </p>
        </Card>

        <Card className="border-border bg-white p-2.5 shadow-none">
          <div className="flex items-center gap-1.5 text-[11px] text-heritage-muted">
            <Clock className="h-3.5 w-3.5 text-colonial-cobalt" />
            <span>Tiempo usado</span>
          </div>
          <p className="mt-1 tabular-nums text-[15px] font-semibold text-heritage-ink">
            {Math.round(itinerary.used_min)} / {itinerary.budget_min} min
          </p>
        </Card>

        <Card className="border-border bg-white p-2.5 shadow-none">
          <div className="flex items-center gap-1.5 text-[11px] text-heritage-muted">
            <Footprints className="h-3.5 w-3.5 text-colonial-cobalt" />
            <span>Caminata</span>
          </div>
          <p className="mt-1 tabular-nums text-[15px] font-semibold text-heritage-ink">
            {formatKm(itinerary.total_walk_distance_m)}
          </p>
        </Card>

        <Card className="border-border bg-white p-2.5 shadow-none">
          <div className="flex items-center gap-1.5 text-[11px] text-heritage-muted">
            <Ticket className="h-3.5 w-3.5 text-colonial-cobalt" />
            <span>Entradas (adulto)</span>
          </div>
          <p className="mt-1 tabular-nums text-[15px] font-semibold text-heritage-ink">
            Entradas: {formatUsd(itinerary.entry_cost_usd_per_person)}
          </p>
        </Card>

        <Card className="border-border bg-white p-2.5 shadow-none">
          <div className="flex items-center gap-1.5 text-[11px] text-heritage-muted">
            <Car className="h-3.5 w-3.5 text-colonial-ochre" />
            <span>Transporte</span>
          </div>
          <p
            className={`mt-1 tabular-nums text-[15px] font-semibold ${
              itinerary.transport_cost_usd > 0 ? "text-colonial-ochre" : "text-heritage-ink"
            }`}
          >
            Taxi: {formatUsd(itinerary.transport_cost_usd)}
          </p>
        </Card>
      </div>

      {/* Replaced stops banner (e.g., plaque photo replacing lower-priority stop) */}
      {itinerary.replaced_stops.length > 0 && (
        <Alert variant="info" className="border-colonial-cobalt/30 bg-colonial-cobalt-soft">
          <ArrowRightLeft className="h-4 w-4 text-colonial-cobalt" />
          <AlertTitle className="text-[12.5px] font-semibold text-colonial-cobalt">
            Reajuste del itinerario por nueva parada prioritaria
          </AlertTitle>
          <AlertDescription className="text-[12px] text-heritage-ink">
            Se reemplazaron paradas de menor interés para mantener el presupuesto de tiempo:{" "}
            <strong>{itinerary.replaced_stops.join(", ")}</strong>.
          </AlertDescription>
        </Alert>
      )}

      {/* Operational warnings */}
      {itinerary.warnings.length > 0 && (
        <Alert variant="warning" className="border-colonial-ochre/30 bg-colonial-ochre-soft">
          <AlertTriangle className="h-4 w-4 text-colonial-ochre" />
          <AlertTitle className="text-[12.5px] font-semibold text-heritage-ink">
            Avisos operativos ({itinerary.warnings.length})
          </AlertTitle>
          <AlertDescription>
            <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[12px] text-heritage-muted">
              {itinerary.warnings.map((w, idx) => (
                <li key={idx}>{w}</li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      )}

      {/* Ordered sequence using @usalyt/ui Timeline */}
      {itinerary.stops.length === 0 ? (
        <Alert>
          <Info className="h-4 w-4" />
          <AlertTitle className="text-[13px]">No fue posible programar paradas</AlertTitle>
          <AlertDescription className="text-[12px]">
            Revisa la pestaña Descartados para ver los motivos exactos de horario, accesibilidad o
            tiempo disponible.
          </AlertDescription>
        </Alert>
      ) : (
        <Timeline aria-label="Secuencia de paradas del itinerario">
          {/* Start origin row */}
          <TimelineItem className="pb-4">
            <TimelineConnector className="left-3.5 top-7 bottom-0 bg-border" />
            <TimelineIcon className="h-7 w-7 shrink-0 border-white bg-colonial-slate text-[11px] font-bold text-white shadow-xs">
              I
            </TimelineIcon>
            <TimelineContent className="pt-0.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <TimelineTitle className="text-[13px] font-semibold text-heritage-ink">
                  Inicio: {itinerary.start_name}
                </TimelineTitle>
                <TimelineTime className="tabular-nums text-[12px] font-medium text-heritage-muted">
                  Salida {itinerary.start_time}
                </TimelineTime>
              </div>
            </TimelineContent>
          </TimelineItem>

          {itinerary.stops.map((stop, idx) => {
            const isLast = idx === itinerary.stops.length - 1;
            const isHovered = hoveredPoiId === stop.poi_id;
            const hasFicha = stop.poi_id.startsWith("ATR-");
            const isTaxi = stop.travel_mode === "taxi";

            return (
              <TimelineItem
                key={`${stop.poi_id}-${stop.order}`}
                className={isLast ? "pb-1" : "pb-3.5"}
              >
                {!isLast && <TimelineConnector className="left-3.5 top-7 bottom-0 bg-border" />}
                <TimelineIcon
                  className={`h-7 w-7 shrink-0 border-2 border-white text-[11.5px] font-bold text-white shadow-xs transition-transform ${
                    stop.is_lunch ? "bg-colonial-ochre" : "bg-colonial-cobalt-mid"
                  } ${isHovered ? "scale-110" : ""}`}
                >
                  {stop.order}
                </TimelineIcon>

                <TimelineContent className="min-w-0 pt-0">
                  <div
                    onMouseEnter={() => setHoveredPoiId(stop.poi_id)}
                    onMouseLeave={() => setHoveredPoiId(null)}
                    className={`relative rounded-lg border px-3 py-2.5 transition-colors ${
                      hasFicha
                        ? "focus-within:ring-2 focus-within:ring-colonial-cobalt focus-within:ring-offset-1"
                        : ""
                    } ${
                      isHovered
                        ? stop.is_lunch
                          ? "border-colonial-ochre/60 bg-colonial-ochre-soft/70"
                          : "border-colonial-cobalt/60 bg-colonial-cobalt-soft/60"
                        : "border-border bg-white hover:border-heritage-muted/40"
                    }`}
                  >
                    <TimelineHeader className="flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <TimelineTitle className="text-[13.5px] font-semibold text-heritage-ink">
                            {hasFicha ? (
                              <button
                                type="button"
                                onClick={() => void openPoiDrawer(stop.poi_id)}
                                className="cursor-pointer text-left after:absolute after:inset-0 after:content-[''] hover:text-colonial-cobalt focus-visible:outline-none"
                              >
                                {stop.name}
                              </button>
                            ) : (
                              stop.name
                            )}
                          </TimelineTitle>
                          {stop.is_lunch && (
                            <Badge
                              variant="outline"
                              className="gap-1 border-colonial-ochre/40 bg-colonial-ochre-soft text-[10.5px] text-colonial-ochre"
                            >
                              <Utensils className="h-2.5 w-2.5" />
                              Almuerzo
                            </Badge>
                          )}
                          {stop.is_large_museum && (
                            <Badge variant="neutral" className="text-[10.5px]">
                              Museo grande
                            </Badge>
                          )}
                        </div>
                        <p className="mt-0.5 text-[11.5px] text-heritage-muted">
                          {getPoiTypeLabel(stop.poi_type)}
                          {hasFicha ? ` · ${stop.poi_id}` : ""}
                        </p>
                      </div>

                      <TimelineTime className="shrink-0 tabular-nums text-[12px] font-semibold text-heritage-ink">
                        {stop.arrival_time} – {stop.departure_time}
                      </TimelineTime>
                    </TimelineHeader>

                    <TimelineDescription className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 tabular-nums text-[11.5px] text-heritage-muted">
                      <span className="inline-flex items-center gap-1">
                        {isTaxi ? (
                          <Car className="h-3 w-3 text-colonial-ochre" />
                        ) : (
                          <Footprints className="h-3 w-3 text-colonial-cobalt" />
                        )}
                        {isTaxi ? "Taxi" : "A pie"} {stop.travel_min.toFixed(1)} min (
                        {formatKm(stop.travel_distance_m)})
                      </span>
                      <span>Estancia: {formatMinutes(stop.visit_min)}</span>
                      <span>Interés: {stop.interest.toFixed(2)}</span>
                      <span>Entrada: {formatUsd(stop.entry_cost_usd)}</span>
                      {stop.transport_cost_usd > 0 && (
                        <span className="font-medium text-colonial-ochre">
                          Taxi: {formatUsd(stop.transport_cost_usd)}
                        </span>
                      )}
                    </TimelineDescription>

                    {stop.notes.length > 0 && (
                      <ul className="mt-1.5 space-y-0.5 border-t border-border/70 pt-1.5 text-[11px] text-heritage-muted">
                        {stop.notes.map((note, noteIdx) => (
                          <li key={noteIdx}>{note}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                </TimelineContent>
              </TimelineItem>
            );
          })}
        </Timeline>
      )}
    </div>
  );
}
