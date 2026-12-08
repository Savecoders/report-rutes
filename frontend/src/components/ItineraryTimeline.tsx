import { Alert, AlertDescription, AlertTitle } from "@usalyt/ui/alert";
import { Badge } from "@usalyt/ui/badge";
import { EmptyStateBlock } from "@usalyt/ui/blocks/empty-state-block";
import { Button } from "@usalyt/ui/button";
import { Card, CardContent } from "@usalyt/ui/card";
import { Separator } from "@usalyt/ui/separator";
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
  Route,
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
      <EmptyStateBlock
        icon={<Route className="h-5 w-5" />}
        title="Sin itinerario calculado todavía"
        description="Solicita una ruta en el chat o ejecuta un escenario determinista para inspeccionar horarios de llegada, costos desglosados de entradas y taxi, y alertas de cierre."
        actionLabel={isComparing ? "Calculando..." : "Simular escenario demo (sin API key)"}
        onAction={() => {
          if (!isComparing) void runComparePreset("wednesday-classic");
        }}
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium text-foreground">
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
          <Badge variant="default">
            {SOLVER_SHORT_LABELS[itinerary.solver] ?? itinerary.solver}
          </Badge>
          {itinerary.wheelchair_mode && <Badge variant="cobalt">Silla de ruedas</Badge>}
          {itinerary.rain_mode && <Badge variant="signal-teal">Modo lluvia</Badge>}
        </div>
      </div>

      {/* KPI Strip using @usalyt/ui Card */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-5">
        <Card>
          <CardContent className="p-2.5">
            <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
              <Sparkles className="h-3.5 w-3.5 text-primary" />
              <span>Interés total</span>
            </div>
            <p className="mt-1 tabular-nums text-[17px] font-semibold text-foreground">
              {itinerary.total_interest.toFixed(2)}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-2.5">
            <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
              <Clock className="h-3.5 w-3.5 text-primary" />
              <span>Tiempo usado</span>
            </div>
            <p className="mt-1 tabular-nums text-[15px] font-semibold text-foreground">
              {Math.round(itinerary.used_min)} / {itinerary.budget_min} min
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-2.5">
            <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
              <Footprints className="h-3.5 w-3.5 text-primary" />
              <span>Caminata</span>
            </div>
            <p className="mt-1 tabular-nums text-[15px] font-semibold text-foreground">
              {formatKm(itinerary.total_walk_distance_m)}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-2.5">
            <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
              <Ticket className="h-3.5 w-3.5 text-primary" />
              <span>Entradas (adulto)</span>
            </div>
            <p className="mt-1 tabular-nums text-[15px] font-semibold text-foreground">
              Entradas: {formatUsd(itinerary.entry_cost_usd_per_person)}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-2.5">
            <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
              <Car className="h-3.5 w-3.5 text-amber-signal" />
              <span>Transporte</span>
            </div>
            <p
              className={`mt-1 tabular-nums text-[15px] font-semibold ${
                itinerary.transport_cost_usd > 0
                  ? "text-amber-signal-foreground"
                  : "text-foreground"
              }`}
            >
              Taxi: {formatUsd(itinerary.transport_cost_usd)}
            </p>
          </CardContent>
        </Card>
      </div>

      {itinerary.replaced_stops.length > 0 && (
        <Alert variant="info">
          <ArrowRightLeft className="h-4 w-4" />
          <AlertTitle>Reajuste del itinerario por nueva parada prioritaria</AlertTitle>
          <AlertDescription>
            Se reemplazaron paradas de menor interés para mantener el presupuesto de tiempo:{" "}
            <strong>{itinerary.replaced_stops.join(", ")}</strong>.
          </AlertDescription>
        </Alert>
      )}

      {itinerary.warnings.length > 0 && (
        <Alert variant="warning">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Avisos operativos ({itinerary.warnings.length})</AlertTitle>
          <AlertDescription>
            <ul className="mt-1 list-disc space-y-0.5 pl-4">
              {itinerary.warnings.map((w, idx) => (
                <li key={idx}>{w}</li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      )}

      {itinerary.stops.length === 0 ? (
        <Alert>
          <Info className="h-4 w-4" />
          <AlertTitle>No fue posible programar paradas</AlertTitle>
          <AlertDescription>
            Revisa la pestaña Descartados para ver los motivos exactos de horario, accesibilidad o
            tiempo disponible.
          </AlertDescription>
        </Alert>
      ) : (
        <Timeline aria-label="Secuencia de paradas del itinerario">
          <TimelineItem className="pb-4">
            <TimelineConnector className="left-3.5 top-7 bottom-0" />
            <TimelineIcon className="h-7 w-7 shrink-0 bg-foreground text-[11px] font-semibold text-background">
              I
            </TimelineIcon>
            <TimelineContent className="pt-0.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <TimelineTitle className="text-[13px] font-semibold">
                  Inicio: {itinerary.start_name}
                </TimelineTitle>
                <TimelineTime className="tabular-nums text-xs">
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
                {!isLast && <TimelineConnector className="left-3.5 top-7 bottom-0" />}
                <TimelineIcon
                  className={`h-7 w-7 shrink-0 text-[11.5px] font-semibold text-primary-foreground transition-transform ${
                    stop.is_lunch ? "bg-amber-signal" : "bg-primary"
                  } ${isHovered ? "scale-110" : ""}`}
                >
                  {stop.order}
                </TimelineIcon>

                <TimelineContent className="min-w-0 pt-0">
                  <Card
                    onMouseEnter={() => setHoveredPoiId(stop.poi_id)}
                    onMouseLeave={() => setHoveredPoiId(null)}
                    className={`relative transition-colors ${
                      isHovered
                        ? stop.is_lunch
                          ? "border-amber-signal/60 bg-amber-signal/5"
                          : "border-primary/60 bg-primary/5"
                        : "hover:border-input"
                    }`}
                  >
                    <CardContent className="px-3 py-2.5">
                      <TimelineHeader className="flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <TimelineTitle className="text-[13.5px] font-semibold">
                              {hasFicha ? (
                                <Button
                                  type="button"
                                  variant="link"
                                  onClick={() => void openPoiDrawer(stop.poi_id)}
                                  className="h-auto p-0 text-left text-[13.5px] font-semibold text-foreground after:absolute after:inset-0 after:content-[''] hover:text-primary"
                                >
                                  {stop.name}
                                </Button>
                              ) : (
                                stop.name
                              )}
                            </TimelineTitle>
                            {stop.is_lunch && (
                              <Badge
                                variant="outline"
                                className="gap-1 border-amber-signal/40 text-amber-signal-foreground"
                              >
                                <Utensils className="h-2.5 w-2.5" />
                                Almuerzo
                              </Badge>
                            )}
                            {stop.is_large_museum && <Badge variant="neutral">Museo grande</Badge>}
                          </div>
                          <p className="mt-0.5 text-[11.5px] text-muted-foreground">
                            {getPoiTypeLabel(stop.poi_type)}
                            {hasFicha ? ` · ${stop.poi_id}` : ""}
                          </p>
                        </div>

                        <TimelineTime className="shrink-0 tabular-nums text-xs font-semibold text-foreground">
                          {stop.arrival_time} – {stop.departure_time}
                        </TimelineTime>
                      </TimelineHeader>

                      <TimelineDescription className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 tabular-nums text-[11.5px]">
                        <span className="inline-flex items-center gap-1">
                          {isTaxi ? (
                            <Car className="h-3 w-3 text-amber-signal" />
                          ) : (
                            <Footprints className="h-3 w-3 text-primary" />
                          )}
                          {isTaxi ? "Taxi" : "A pie"} {stop.travel_min.toFixed(1)} min (
                          {formatKm(stop.travel_distance_m)})
                        </span>
                        <span>Estancia: {formatMinutes(stop.visit_min)}</span>
                        <span>Interés: {stop.interest.toFixed(2)}</span>
                        <span>Entrada: {formatUsd(stop.entry_cost_usd)}</span>
                        {stop.transport_cost_usd > 0 && (
                          <span className="font-medium text-amber-signal-foreground">
                            Taxi: {formatUsd(stop.transport_cost_usd)}
                          </span>
                        )}
                      </TimelineDescription>

                      {stop.notes.length > 0 && (
                        <>
                          <Separator className="my-1.5" />
                          <ul className="space-y-0.5 text-[11px] text-muted-foreground">
                            {stop.notes.map((note, noteIdx) => (
                              <li key={noteIdx}>{note}</li>
                            ))}
                          </ul>
                        </>
                      )}
                    </CardContent>
                  </Card>
                </TimelineContent>
              </TimelineItem>
            );
          })}
        </Timeline>
      )}
    </div>
  );
}
