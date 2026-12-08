import { Badge } from "@usalyt/ui/badge";
import { Input } from "@usalyt/ui/input";
import { Spinner } from "@usalyt/ui/spinner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@usalyt/ui/table";
import { Accessibility, CloudRain, Search } from "lucide-react";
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
      <div className="flex items-center gap-2 rounded-lg border border-border bg-white p-5 text-[13px] text-heritage-muted">
        <Spinner size="sm" variant="primary" />
        <span>Cargando catálogo de atractivos del Centro Histórico...</span>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="space-y-2.5 rounded-lg border border-border bg-white p-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-[200px] flex-1">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-heritage-muted" />
            <Input
              inputSize="sm"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Buscar por nombre, alias o código ATR..."
              className="pl-8 text-[12.5px]"
              aria-label="Filtrar catálogo de atractivos"
            />
          </div>

          <button
            type="button"
            onClick={() => setOnlyIndoor((v) => !v)}
            className={`inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-md border px-2.5 text-[11.5px] font-medium transition-colors ${
              onlyIndoor
                ? "border-signal-teal/50 bg-signal-teal/10 text-signal-teal-foreground"
                : "border-border bg-heritage-parchment text-heritage-muted hover:text-heritage-ink"
            }`}
          >
            <CloudRain className="h-3.5 w-3.5" />
            Bajo techo
          </button>

          <button
            type="button"
            onClick={() => setOnlyWheelchair((v) => !v)}
            className={`inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-md border px-2.5 text-[11.5px] font-medium transition-colors ${
              onlyWheelchair
                ? "border-colonial-cobalt/50 bg-colonial-cobalt-soft text-colonial-cobalt"
                : "border-border bg-heritage-parchment text-heritage-muted hover:text-heritage-ink"
            }`}
          >
            <Accessibility className="h-3.5 w-3.5" />
            Accesible
          </button>
        </div>

        <div className="flex flex-wrap gap-1">
          {FILTER_TYPES.map((t) => {
            const active = selectedType === t.value;
            return (
              <button
                key={t.value}
                type="button"
                onClick={() => setSelectedType(t.value)}
                className={`cursor-pointer rounded border px-2 py-0.5 text-[11px] font-medium transition-colors ${
                  active
                    ? "border-colonial-cobalt bg-colonial-cobalt text-white"
                    : "border-border bg-white text-heritage-muted hover:border-heritage-muted/50 hover:text-heritage-ink"
                }`}
              >
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="overflow-hidden rounded-lg border border-border bg-white">
        <div className="border-b border-border bg-heritage-parchment/70 px-3.5 py-1.5 tabular-nums text-[11.5px] text-heritage-muted">
          Mostrando {filtered.length} de {catalog.length} atractivos en cobertura peatonal
        </div>

        {filtered.length === 0 ? (
          <div className="p-5 text-[12.5px] text-heritage-muted">
            {catalog.length === 0
              ? "No hay datos de catálogo disponibles. Verifica que el servidor FastAPI esté en ejecución."
              : "Ningún atractivo coincide con los filtros seleccionados."}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="text-[12px]">Atractivo</TableHead>
                  <TableHead className="text-[12px]">Tipo</TableHead>
                  <TableHead className="text-right text-[12px]">Duración</TableHead>
                  <TableHead className="text-right text-[12px]">Entrada</TableHead>
                  <TableHead className="text-[12px]">Condiciones</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filtered.map((poi) => (
                  <TableRow
                    key={poi.id}
                    onClick={() => void openPoiDrawer(poi.id)}
                    className="cursor-pointer hover:bg-colonial-cobalt-soft/45"
                  >
                    <TableCell className="py-2">
                      <div className="text-[12.5px] font-medium text-heritage-ink">{poi.name}</div>
                      <div className="tabular-nums text-[11px] text-heritage-muted">
                        {poi.id} · {poi.parish}
                      </div>
                    </TableCell>
                    <TableCell className="py-2 text-[12px] text-heritage-muted">
                      {getPoiTypeLabel(poi.poi_type)}
                    </TableCell>
                    <TableCell className="py-2 text-right tabular-nums text-[12px]">
                      {poi.duration_min} min
                    </TableCell>
                    <TableCell className="py-2 text-right tabular-nums text-[12px]">
                      {poi.price_usd > 0 ? formatUsd(poi.price_usd) : "Libre / n. d."}
                    </TableCell>
                    <TableCell className="py-2">
                      <div className="flex flex-wrap gap-1">
                        {poi.indoor ? (
                          <Badge variant="neutral" className="text-[10.5px]">
                            Interior
                          </Badge>
                        ) : (
                          <Badge variant="outline" className="text-[10.5px]">
                            Exterior
                          </Badge>
                        )}
                        {poi.wheelchair_recommended && (
                          <Badge variant="cobalt" className="text-[10.5px]">
                            Recomendado silla
                          </Badge>
                        )}
                        {poi.slope_zone && (
                          <Badge
                            variant="outline"
                            className="border-colonial-ochre/40 bg-colonial-ochre-soft text-[10.5px] text-colonial-ochre"
                          >
                            Pendiente
                          </Badge>
                        )}
                        {poi.description_truncated && (
                          <Badge variant="outline" className="text-[10.5px]">
                            DBF truncado
                          </Badge>
                        )}
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </div>
    </div>
  );
}
