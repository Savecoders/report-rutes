import { Badge } from "@usalyt/ui/badge";
import { EmptyStateBlock } from "@usalyt/ui/blocks/empty-state-block";
import { Button } from "@usalyt/ui/button";
import { Card, CardContent, CardHeader } from "@usalyt/ui/card";
import { Input } from "@usalyt/ui/input";
import { Spinner } from "@usalyt/ui/spinner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@usalyt/ui/table";
import { Toggle } from "@usalyt/ui/toggle";
import { Accessibility, BookOpen, CloudRain, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { formatUsd, getPoiTypeLabel, POI_TYPE_LABELS } from "@/lib/format";
import { useSessionStore } from "@/store/useSessionStore";
import type { PoiType } from "@/types/api";

const FILTER_TYPES: Array<{ value: "all" | PoiType; label: string }> = [
  { value: "all", label: "Todos" },
  { value: "iglesia_convento", label: POI_TYPE_LABELS.iglesia_convento },
  { value: "museo_grande", label: POI_TYPE_LABELS.museo_grande },
  { value: "museo_pequeno", label: POI_TYPE_LABELS.museo_pequeno },
  { value: "plaza", label: POI_TYPE_LABELS.plaza },
  { value: "centro_cultural", label: POI_TYPE_LABELS.centro_cultural },
  { value: "mercado", label: POI_TYPE_LABELS.mercado },
  { value: "teatro", label: POI_TYPE_LABELS.teatro },
  { value: "basilica", label: POI_TYPE_LABELS.basilica },
  { value: "monumento", label: POI_TYPE_LABELS.monumento },
];

function normalize(raw: string): string {
  return raw
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

export function CatalogPanel() {
  const catalog = useSessionStore((s) => s.catalog);
  const catalogLoading = useSessionStore((s) => s.catalogLoading);
  const openPoiDrawer = useSessionStore((s) => s.openPoiDrawer);

  const [query, setQuery] = useState("");
  const [selectedType, setSelectedType] = useState<"all" | PoiType>("all");
  const [onlyIndoor, setOnlyIndoor] = useState(false);
  const [onlyWheelchair, setOnlyWheelchair] = useState(false);

  const filtered = useMemo(() => {
    const qn = normalize(query.trim());
    return catalog.filter((poi) => {
      if (selectedType !== "all" && poi.poi_type !== selectedType) return false;
      if (onlyIndoor && !poi.indoor) return false;
      if (onlyWheelchair && !poi.wheelchair_reachable) return false;
      if (qn) {
        const matchName = normalize(poi.name).includes(qn);
        const matchId = normalize(poi.id).includes(qn);
        const matchAlias = poi.aliases.some((a) => normalize(a).includes(qn));
        const matchParish = normalize(poi.parish).includes(qn);
        if (!matchName && !matchId && !matchAlias && !matchParish) return false;
      }
      return true;
    });
  }, [catalog, onlyIndoor, onlyWheelchair, query, selectedType]);

  if (catalogLoading) {
    return (
      <Card>
        <CardContent className="flex items-center gap-2 p-5 text-[13px] text-muted-foreground">
          <Spinner size="sm" variant="primary" />
          <span>Cargando catálogo de atractivos del Centro Histórico...</span>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-3">
      <Card>
        <CardContent className="space-y-2.5 p-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative min-w-[200px] flex-1">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
              <Input
                inputSize="sm"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Buscar por nombre, alias o código ATR..."
                className="pl-8"
                aria-label="Filtrar catálogo de atractivos"
              />
            </div>

            <Toggle
              variant="outline"
              size="sm"
              pressed={onlyIndoor}
              onPressedChange={setOnlyIndoor}
              className="gap-1.5 text-xs"
            >
              <CloudRain className="h-3.5 w-3.5" />
              Bajo techo
            </Toggle>

            <Toggle
              variant="outline"
              size="sm"
              pressed={onlyWheelchair}
              onPressedChange={setOnlyWheelchair}
              className="gap-1.5 text-xs"
            >
              <Accessibility className="h-3.5 w-3.5" />
              Accesible
            </Toggle>
          </div>

          <div className="flex flex-wrap gap-1">
            {FILTER_TYPES.map((t) => {
              const active = selectedType === t.value;
              return (
                <Button
                  key={t.value}
                  type="button"
                  size="sm"
                  variant={active ? "default" : "outline"}
                  onClick={() => setSelectedType(t.value)}
                  className="h-6 px-2 text-[11px]"
                >
                  {t.label}
                </Button>
              );
            })}
          </div>
        </CardContent>
      </Card>

      <Card className="overflow-hidden">
        <CardHeader className="border-b border-border bg-muted/40 px-3.5 py-1.5 tabular-nums text-[11.5px] text-muted-foreground">
          Mostrando {filtered.length} de {catalog.length} atractivos en cobertura peatonal
        </CardHeader>

        <CardContent className="p-0">
          {filtered.length === 0 ? (
            <div className="p-4">
              <EmptyStateBlock
                icon={<BookOpen className="h-5 w-5" />}
                title="Sin coincidencias"
                description={
                  catalog.length === 0
                    ? "No hay datos de catálogo disponibles. Verifica que el servidor FastAPI esté en ejecución."
                    : "Ningún atractivo coincide con los filtros seleccionados."
                }
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Atractivo</TableHead>
                    <TableHead>Tipo</TableHead>
                    <TableHead className="text-right">Duración</TableHead>
                    <TableHead className="text-right">Entrada</TableHead>
                    <TableHead>Condiciones</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filtered.map((poi) => (
                    <TableRow
                      key={poi.id}
                      onClick={() => void openPoiDrawer(poi.id)}
                      className="cursor-pointer"
                    >
                      <TableCell className="py-2">
                        <div className="text-[12.5px] font-medium text-foreground">{poi.name}</div>
                        <div className="tabular-nums text-[11px] text-muted-foreground">
                          {poi.id} · {poi.parish}
                        </div>
                      </TableCell>
                      <TableCell className="py-2 text-xs text-muted-foreground">
                        {getPoiTypeLabel(poi.poi_type)}
                      </TableCell>
                      <TableCell className="py-2 text-right tabular-nums text-xs">
                        {poi.duration_min} min
                      </TableCell>
                      <TableCell className="py-2 text-right tabular-nums text-xs">
                        {poi.price_usd > 0 ? formatUsd(poi.price_usd) : "Libre / n. d."}
                      </TableCell>
                      <TableCell className="py-2">
                        <div className="flex flex-wrap gap-1">
                          {poi.indoor ? (
                            <Badge variant="neutral">Interior</Badge>
                          ) : (
                            <Badge variant="outline">Exterior</Badge>
                          )}
                          {poi.wheelchair_recommended && (
                            <Badge variant="cobalt">Recomendado silla</Badge>
                          )}
                          {poi.slope_zone && (
                            <Badge
                              variant="outline"
                              className="border-amber-signal/40 bg-amber-signal/10 text-amber-signal-foreground"
                            >
                              Pendiente
                            </Badge>
                          )}
                          {poi.description_truncated && (
                            <Badge variant="outline">DBF truncado</Badge>
                          )}
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
