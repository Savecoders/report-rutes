import { Alert, AlertDescription, AlertTitle } from "@usalyt/ui/alert";
import { Badge } from "@usalyt/ui/badge";
import { Separator } from "@usalyt/ui/separator";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@usalyt/ui/sheet";
import { Spinner } from "@usalyt/ui/spinner";
import {
  Accessibility,
  AlertCircle,
  Clock,
  CloudRain,
  ExternalLink,
  MapPin,
  Mountain,
  PawPrint,
  Sun,
  Tag,
  Ticket,
} from "lucide-react";
import {
  formatMinOfDay,
  formatUsd,
  getPoiTypeLabel,
  googleMapsUrl,
  SCHEDULE_MODE_LABELS,
  WEEKDAY_NAMES,
} from "@/lib/format";
import { useSessionStore } from "@/store/useSessionStore";

const DURATION_SOURCE_LABEL: Record<string, string> = {
  guide_exact: "Guía oficial (exacta)",
  default_tier: "Categoría estándar",
};

const PRICE_SOURCE_LABEL: Record<string, string> = {
  guide_exact: "Tarifa oficial guía",
  default_tier: "Tarifa referencial",
  unlisted: "Sin tarifa publicada",
};

export function PoiDrawer() {
  const selectedPoiId = useSessionStore((s) => s.selectedPoiId);
  const selectedPoi = useSessionStore((s) => s.selectedPoi);
  const isLoadingPoi = useSessionStore((s) => s.isLoadingPoi);
  const closePoiDrawer = useSessionStore((s) => s.closePoiDrawer);

  const isOpen = selectedPoiId !== null;
  const weekdayEntries = selectedPoi
    ? Object.entries(selectedPoi.schedule.by_weekday).sort(([a], [b]) => Number(a) - Number(b))
    : [];

  return (
    <Sheet
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) closePoiDrawer();
      }}
    >
      <SheetContent
        side="right"
        closeLabel="Cerrar ficha patrimonial"
        className="w-full max-w-[460px] bg-white px-6 py-5 sm:max-w-[460px]"
      >
        {isLoadingPoi && !selectedPoi ? (
          <div className="flex h-48 items-center justify-center gap-2 text-[13px] text-heritage-muted">
            <Spinner size="md" variant="primary" />
            <span>Cargando ficha {selectedPoiId}...</span>
          </div>
        ) : selectedPoi ? (
          <div className="space-y-5 pb-6">
            <SheetHeader className="mb-0 space-y-2 pr-8 text-left">
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge variant="cobalt" className="tabular-nums text-[11px]">
                  {selectedPoi.id}
                </Badge>
                <Badge variant="neutral" className="text-[11px]">
                  {getPoiTypeLabel(selectedPoi.poi_type)}
                </Badge>
                {selectedPoi.is_large_museum && (
                  <Badge variant="outline" className="text-[11px]">
                    Museo grande
                  </Badge>
                )}
                {selectedPoi.is_lunch_spot && (
                  <Badge
                    variant="outline"
                    className="border-colonial-ochre/40 bg-colonial-ochre-soft text-[11px] text-colonial-ochre"
                  >
                    Zona de almuerzo
                  </Badge>
                )}
                {selectedPoi.description_truncated && (
                  <Badge
                    variant="outline"
                    className="border-colonial-ochre/40 bg-colonial-ochre-soft text-[11px] text-colonial-ochre"
                  >
                    Descripción truncada (DBF 254 B)
                  </Badge>
                )}
              </div>

              <SheetTitle className="font-display text-[22px] font-semibold leading-snug text-heritage-ink">
                {selectedPoi.name}
              </SheetTitle>

              <SheetDescription className="flex items-start gap-1.5 text-[12.5px] text-heritage-muted">
                <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-colonial-cobalt" />
                <span>
                  {selectedPoi.address ? `${selectedPoi.address} · ` : ""}
                  Parroquia {selectedPoi.parish}
                </span>
              </SheetDescription>
            </SheetHeader>

            <Separator />

            {/* Duration & Price auditability cards */}
            <div className="grid grid-cols-2 gap-2.5">
              <div className="rounded-md border border-border bg-heritage-parchment/70 p-3">
                <div className="flex items-center gap-1.5 text-[11.5px] text-heritage-muted">
                  <Clock className="h-3.5 w-3.5 text-colonial-cobalt" />
                  <span>Duración estimada</span>
                </div>
                <p className="mt-1 tabular-nums text-[16px] font-semibold text-heritage-ink">
                  {selectedPoi.duration_min} min
                </p>
                <p className="mt-0.5 text-[11px] text-heritage-muted">
                  Fuente:{" "}
                  {DURATION_SOURCE_LABEL[selectedPoi.duration_source] ??
                    selectedPoi.duration_source}
                </p>
              </div>

              <div className="rounded-md border border-border bg-heritage-parchment/70 p-3">
                <div className="flex items-center gap-1.5 text-[11.5px] text-heritage-muted">
                  <Ticket className="h-3.5 w-3.5 text-colonial-cobalt" />
                  <span>Entrada adulto</span>
                </div>
                <p className="mt-1 tabular-nums text-[16px] font-semibold text-heritage-ink">
                  {selectedPoi.price_usd > 0 ? formatUsd(selectedPoi.price_usd) : "USD 0.00"}
                </p>
                <p className="mt-0.5 text-[11px] text-heritage-muted">
                  Fuente: {PRICE_SOURCE_LABEL[selectedPoi.price_source] ?? selectedPoi.price_source}
                </p>
              </div>
            </div>

            {selectedPoi.price_note && (
              <p className="rounded-md border border-border bg-heritage-parchment/50 px-3 py-2 text-[12px] text-heritage-muted">
                <strong className="text-heritage-ink">Nota tarifaria:</strong>{" "}
                {selectedPoi.price_note}
              </p>
            )}

            {/* Description + truncation notice */}
            <div className="space-y-2">
              <h4 className="text-[12.5px] font-semibold text-heritage-ink">Descripción</h4>
              <p className="text-[13px] leading-relaxed text-heritage-ink/90">
                {selectedPoi.description || "Sin descripción registrada en la ficha fuente."}
              </p>
              {selectedPoi.description_truncated && (
                <Alert
                  variant="warning"
                  className="border-colonial-ochre/30 bg-colonial-ochre-soft py-2"
                >
                  <AlertCircle className="h-4 w-4 text-colonial-ochre" />
                  <AlertTitle className="text-[12px] text-heritage-ink">
                    Registro truncado en origen
                  </AlertTitle>
                  <AlertDescription className="text-[11.5px] text-heritage-muted">
                    La ficha original del Geoportal está cortada por el límite histórico de 254
                    bytes del formato DBF.
                  </AlertDescription>
                </Alert>
              )}
            </div>

            {/* Accessibility & site conditions */}
            <div className="space-y-2">
              <h4 className="text-[12.5px] font-semibold text-heritage-ink">
                Condiciones de visita y accesibilidad
              </h4>
              <div className="grid grid-cols-2 gap-2 text-[12px]">
                <div className="flex items-center gap-2 rounded-md border border-border px-2.5 py-2">
                  {selectedPoi.indoor ? (
                    <CloudRain className="h-3.5 w-3.5 shrink-0 text-signal-teal" />
                  ) : (
                    <Sun className="h-3.5 w-3.5 shrink-0 text-colonial-ochre" />
                  )}
                  <span>{selectedPoi.indoor ? "Espacio bajo techo" : "Espacio al aire libre"}</span>
                </div>

                <div className="flex items-center gap-2 rounded-md border border-border px-2.5 py-2">
                  <PawPrint className="h-3.5 w-3.5 shrink-0 text-heritage-muted" />
                  <span>
                    Mascotas:{" "}
                    {selectedPoi.pets_allowed === true
                      ? "Permitidas"
                      : selectedPoi.pets_allowed === false
                        ? "No permitidas"
                        : "No especificado"}
                  </span>
                </div>

                <div className="flex items-center gap-2 rounded-md border border-border px-2.5 py-2">
                  <Accessibility className="h-3.5 w-3.5 shrink-0 text-colonial-cobalt" />
                  <span>
                    {selectedPoi.wheelchair_recommended
                      ? "Recomendado en silla"
                      : selectedPoi.wheelchair_reachable
                        ? "Alcanzable sin gradas"
                        : "Acceso restringido"}
                  </span>
                </div>

                <div className="flex items-center gap-2 rounded-md border border-border px-2.5 py-2">
                  <Mountain className="h-3.5 w-3.5 shrink-0 text-colonial-ochre" />
                  <span>{selectedPoi.slope_zone ? "Zona con pendiente" : "Terreno moderado"}</span>
                </div>
              </div>
            </div>

            {/* Schedule raw + normalized */}
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <h4 className="text-[12.5px] font-semibold text-heritage-ink">Horario</h4>
                <Badge variant="outline" className="text-[10.5px]">
                  {SCHEDULE_MODE_LABELS[selectedPoi.schedule.mode] ?? selectedPoi.schedule.mode}
                </Badge>
              </div>

              {selectedPoi.schedule.raw_text && (
                <div className="rounded-md border border-border bg-heritage-parchment/70 px-3 py-2 text-[12px] text-heritage-ink">
                  <span className="block text-[10.5px] font-medium text-heritage-muted">
                    Texto literal de la ficha
                  </span>
                  <span className="mt-0.5 block">{selectedPoi.schedule.raw_text}</span>
                </div>
              )}

              {weekdayEntries.length > 0 && (
                <dl className="divide-y divide-border/70 rounded-md border border-border text-[12px]">
                  {weekdayEntries.map(([dayKey, intervals]) => (
                    <div key={dayKey} className="flex items-center justify-between px-3 py-1.5">
                      <dt className="font-medium text-heritage-ink">
                        {WEEKDAY_NAMES[Number(dayKey)] ?? `Día ${dayKey}`}
                      </dt>
                      <dd className="tabular-nums text-heritage-muted">
                        {intervals.length === 0
                          ? "Cerrado"
                          : intervals
                              .map((iv) => {
                                const base = `${formatMinOfDay(iv.open_min)} – ${formatMinOfDay(iv.close_min)}`;
                                return iv.last_entry_min !== null
                                  ? `${base} (últ. ing. ${formatMinOfDay(iv.last_entry_min)})`
                                  : base;
                              })
                              .join(" / ")}
                      </dd>
                    </div>
                  ))}
                </dl>
              )}

              {selectedPoi.schedule.notes && (
                <p className="text-[11.5px] text-heritage-muted">{selectedPoi.schedule.notes}</p>
              )}
            </div>

            {/* Aliases */}
            {selectedPoi.aliases.length > 0 && (
              <div className="space-y-1.5">
                <h4 className="flex items-center gap-1.5 text-[12.5px] font-semibold text-heritage-ink">
                  <Tag className="h-3.5 w-3.5 text-heritage-muted" />
                  <span>Alias y nombres locales</span>
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {selectedPoi.aliases.map((alias) => (
                    <Badge key={alias} variant="secondary" className="text-[11px] font-normal">
                      {alias}
                    </Badge>
                  ))}
                </div>
              </div>
            )}

            <Separator />

            {/* Coordinates & external link */}
            <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
              <div className="tabular-nums text-heritage-muted">
                <div>
                  Coord.: {selectedPoi.lat.toFixed(6)}, {selectedPoi.lon.toFixed(6)}
                </div>
                {selectedPoi.snap_distance_m !== null && (
                  <div className="text-[11px]">
                    Ajuste a red peatonal: {selectedPoi.snap_distance_m.toFixed(1)} m
                  </div>
                )}
              </div>

              <a
                href={googleMapsUrl(selectedPoi.lat, selectedPoi.lon)}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-8 items-center gap-1.5 rounded-md bg-colonial-cobalt px-3 text-[12px] font-medium text-white transition-colors hover:bg-colonial-cobalt/90"
              >
                <span>Abrir en Google Maps</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
          </div>
        ) : (
          <div className="py-10 text-center text-[13px] text-heritage-muted">
            No se encontró información para el atractivo seleccionado.
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
