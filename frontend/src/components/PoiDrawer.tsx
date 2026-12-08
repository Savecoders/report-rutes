import { Alert, AlertDescription, AlertTitle } from "@usalyt/ui/alert";
import { Badge } from "@usalyt/ui/badge";
import { buttonVariants } from "@usalyt/ui/button";
import { Card, CardContent } from "@usalyt/ui/card";
import { Separator } from "@usalyt/ui/separator";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@usalyt/ui/sheet";
import { Spinner } from "@usalyt/ui/spinner";
import { Table, TableBody, TableCell, TableRow } from "@usalyt/ui/table";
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
        className="w-full max-w-[460px] px-6 py-5 sm:max-w-[460px]"
      >
        {isLoadingPoi && !selectedPoi ? (
          <div className="flex h-48 items-center justify-center gap-2 text-[13px] text-muted-foreground">
            <Spinner size="md" variant="primary" />
            <span>Cargando ficha {selectedPoiId}...</span>
          </div>
        ) : selectedPoi ? (
          <div className="space-y-5 pb-6">
            <SheetHeader className="mb-0 space-y-2 pr-8 text-left">
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge variant="default" className="tabular-nums">
                  {selectedPoi.id}
                </Badge>
                <Badge variant="neutral">{getPoiTypeLabel(selectedPoi.poi_type)}</Badge>
                {selectedPoi.is_large_museum && <Badge variant="outline">Museo grande</Badge>}
                {selectedPoi.is_lunch_spot && (
                  <Badge
                    variant="outline"
                    className="border-amber-signal/40 bg-amber-signal/10 text-amber-signal-foreground"
                  >
                    Zona de almuerzo
                  </Badge>
                )}
                {selectedPoi.description_truncated && (
                  <Badge
                    variant="outline"
                    className="border-amber-signal/40 bg-amber-signal/10 text-amber-signal-foreground"
                  >
                    Descripción truncada (DBF 254 B)
                  </Badge>
                )}
              </div>

              <SheetTitle className="text-xl font-semibold leading-snug">
                {selectedPoi.name}
              </SheetTitle>

              <SheetDescription className="flex items-start gap-1.5 text-[12.5px]">
                <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
                <span>
                  {selectedPoi.address ? `${selectedPoi.address} · ` : ""}
                  Parroquia {selectedPoi.parish}
                </span>
              </SheetDescription>
            </SheetHeader>

            <Separator />

            <div className="grid grid-cols-2 gap-2.5">
              <Card variant="subtle">
                <CardContent className="p-3">
                  <div className="flex items-center gap-1.5 text-[11.5px] text-muted-foreground">
                    <Clock className="h-3.5 w-3.5 text-primary" />
                    <span>Duración estimada</span>
                  </div>
                  <p className="mt-1 tabular-nums text-base font-semibold text-foreground">
                    {selectedPoi.duration_min} min
                  </p>
                  <p className="mt-0.5 text-[11px] text-muted-foreground">
                    Fuente:{" "}
                    {DURATION_SOURCE_LABEL[selectedPoi.duration_source] ??
                      selectedPoi.duration_source}
                  </p>
                </CardContent>
              </Card>

              <Card variant="subtle">
                <CardContent className="p-3">
                  <div className="flex items-center gap-1.5 text-[11.5px] text-muted-foreground">
                    <Ticket className="h-3.5 w-3.5 text-primary" />
                    <span>Entrada adulto</span>
                  </div>
                  <p className="mt-1 tabular-nums text-base font-semibold text-foreground">
                    {selectedPoi.price_usd > 0 ? formatUsd(selectedPoi.price_usd) : "USD 0.00"}
                  </p>
                  <p className="mt-0.5 text-[11px] text-muted-foreground">
                    Fuente:{" "}
                    {PRICE_SOURCE_LABEL[selectedPoi.price_source] ?? selectedPoi.price_source}
                  </p>
                </CardContent>
              </Card>
            </div>

            {selectedPoi.price_note && (
              <Alert>
                <AlertDescription className="text-xs">
                  <strong className="text-foreground">Nota tarifaria:</strong>{" "}
                  {selectedPoi.price_note}
                </AlertDescription>
              </Alert>
            )}

            <div className="space-y-2">
              <h4 className="text-[12.5px] font-semibold text-foreground">Descripción</h4>
              <p className="text-[13px] leading-relaxed text-foreground/90">
                {selectedPoi.description || "Sin descripción registrada en la ficha fuente."}
              </p>
              {selectedPoi.description_truncated && (
                <Alert variant="warning">
                  <AlertCircle className="h-4 w-4" />
                  <AlertTitle>Registro truncado en origen</AlertTitle>
                  <AlertDescription>
                    La ficha original del Geoportal está cortada por el límite histórico de 254
                    bytes del formato DBF.
                  </AlertDescription>
                </Alert>
              )}
            </div>

            <div className="space-y-2">
              <h4 className="text-[12.5px] font-semibold text-foreground">
                Condiciones de visita y accesibilidad
              </h4>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <Card>
                  <CardContent className="flex items-center gap-2 px-2.5 py-2">
                    {selectedPoi.indoor ? (
                      <CloudRain className="h-3.5 w-3.5 shrink-0 text-signal-teal" />
                    ) : (
                      <Sun className="h-3.5 w-3.5 shrink-0 text-amber-signal" />
                    )}
                    <span>
                      {selectedPoi.indoor ? "Espacio bajo techo" : "Espacio al aire libre"}
                    </span>
                  </CardContent>
                </Card>

                <Card>
                  <CardContent className="flex items-center gap-2 px-2.5 py-2">
                    <PawPrint className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                    <span>
                      Mascotas:{" "}
                      {selectedPoi.pets_allowed === true
                        ? "Permitidas"
                        : selectedPoi.pets_allowed === false
                          ? "No permitidas"
                          : "No especificado"}
                    </span>
                  </CardContent>
                </Card>

                <Card>
                  <CardContent className="flex items-center gap-2 px-2.5 py-2">
                    <Accessibility className="h-3.5 w-3.5 shrink-0 text-cobalt" />
                    <span>
                      {selectedPoi.wheelchair_recommended
                        ? "Recomendado en silla"
                        : selectedPoi.wheelchair_reachable
                          ? "Alcanzable sin gradas"
                          : "Acceso restringido"}
                    </span>
                  </CardContent>
                </Card>

                <Card>
                  <CardContent className="flex items-center gap-2 px-2.5 py-2">
                    <Mountain className="h-3.5 w-3.5 shrink-0 text-amber-signal" />
                    <span>
                      {selectedPoi.slope_zone ? "Zona con pendiente" : "Terreno moderado"}
                    </span>
                  </CardContent>
                </Card>
              </div>
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <h4 className="text-[12.5px] font-semibold text-foreground">Horario</h4>
                <Badge variant="outline">
                  {SCHEDULE_MODE_LABELS[selectedPoi.schedule.mode] ?? selectedPoi.schedule.mode}
                </Badge>
              </div>

              {selectedPoi.schedule.raw_text && (
                <Card variant="subtle">
                  <CardContent className="px-3 py-2 text-xs text-foreground">
                    <span className="block text-[10.5px] font-medium text-muted-foreground">
                      Texto literal de la ficha
                    </span>
                    <span className="mt-0.5 block">{selectedPoi.schedule.raw_text}</span>
                  </CardContent>
                </Card>
              )}

              {weekdayEntries.length > 0 && (
                <Card className="overflow-hidden">
                  <Table>
                    <TableBody>
                      {weekdayEntries.map(([dayKey, intervals]) => (
                        <TableRow key={dayKey}>
                          <TableCell className="py-1.5 text-xs font-medium text-foreground">
                            {WEEKDAY_NAMES[Number(dayKey)] ?? `Día ${dayKey}`}
                          </TableCell>
                          <TableCell className="py-1.5 text-right tabular-nums text-xs text-muted-foreground">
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
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </Card>
              )}

              {selectedPoi.schedule.notes && (
                <p className="text-[11.5px] text-muted-foreground">{selectedPoi.schedule.notes}</p>
              )}
            </div>

            {selectedPoi.aliases.length > 0 && (
              <div className="space-y-1.5">
                <h4 className="flex items-center gap-1.5 text-[12.5px] font-semibold text-foreground">
                  <Tag className="h-3.5 w-3.5 text-muted-foreground" />
                  <span>Alias y nombres locales</span>
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {selectedPoi.aliases.map((alias) => (
                    <Badge key={alias} variant="secondary" className="font-normal">
                      {alias}
                    </Badge>
                  ))}
                </div>
              </div>
            )}

            <Separator />

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="tabular-nums text-muted-foreground">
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
                className={buttonVariants({ size: "sm", className: "gap-1.5" })}
              >
                <span>Abrir en Google Maps</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
          </div>
        ) : (
          <div className="py-10 text-center text-[13px] text-muted-foreground">
            No se encontró información para el atractivo seleccionado.
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
