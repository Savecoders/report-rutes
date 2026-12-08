import { Badge } from "@usalyt/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@usalyt/ui/table";
import { CheckCircle2 } from "lucide-react";
import { EXCLUSION_REASON_META } from "@/lib/format";
import { useSessionStore } from "@/store/useSessionStore";
import type { ExclusionReasonCode } from "@/types/api";

function getBadgeVariant(
  code: ExclusionReasonCode
): "neutral" | "coral-red" | "cobalt" | "signal-teal" | "outline" {
  const tone = EXCLUSION_REASON_META[code]?.tone ?? "neutral";
  if (tone === "red") return "coral-red";
  if (tone === "cobalt") return "cobalt";
  if (tone === "teal") return "signal-teal";
  if (tone === "amber") return "outline";
  return "neutral";
}

export function ExcludedList() {
  const itinerary = useSessionStore((s) => s.itinerary);
  const hoveredPoiId = useSessionStore((s) => s.hoveredPoiId);
  const setHoveredPoiId = useSessionStore((s) => s.setHoveredPoiId);
  const openPoiDrawer = useSessionStore((s) => s.openPoiDrawer);

  if (!itinerary) {
    return (
      <div className="rounded-lg border border-dashed border-border bg-white p-5 text-[12.5px] text-heritage-muted">
        Cuando generes una ruta, aquí aparecerá el registro transparente de cada candidato omitido y
        la regla exacta que motivó su descarte.
      </div>
    );
  }

  if (itinerary.excluded.length === 0) {
    return (
      <div className="flex items-center gap-2.5 rounded-lg border border-border bg-white p-4 text-[13px] text-heritage-ink">
        <CheckCircle2 className="h-4 w-4 shrink-0 text-pulse-green" />
        <span>Todos los atractivos candidatos evaluados fueron incluidos en el itinerario.</span>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-lg border border-border bg-white">
      <div className="flex items-center justify-between border-b border-border bg-heritage-parchment/70 px-3.5 py-2 text-[12px] text-heritage-muted">
        <span>
          Candidatos descartados por restricciones de horario, acceso o presupuesto (
          {itinerary.excluded.length})
        </span>
        <span className="hidden sm:inline">Pulsa una fila para ver la ficha</span>
      </div>

      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-[220px] text-[12px]">Atractivo</TableHead>
              <TableHead className="w-[82px] text-right text-[12px]">Interés</TableHead>
              <TableHead className="w-[180px] text-[12px]">Motivo</TableHead>
              <TableHead className="text-[12px]">Explicación</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {itinerary.excluded.map((item, idx) => {
              const meta = EXCLUSION_REASON_META[item.reason_code];
              const isAmber = meta?.tone === "amber";
              const isHovered = hoveredPoiId === item.poi_id;
              const hasFicha = item.poi_id.startsWith("ATR-");

              return (
                <TableRow
                  key={`${item.poi_id}-${idx}`}
                  onMouseEnter={() => setHoveredPoiId(item.poi_id)}
                  onMouseLeave={() => setHoveredPoiId(null)}
                  onClick={() => {
                    if (hasFicha) void openPoiDrawer(item.poi_id);
                  }}
                  className={`${hasFicha ? "cursor-pointer" : ""} ${
                    isHovered ? "bg-colonial-cobalt-soft/50" : ""
                  }`}
                >
                  <TableCell className="align-top py-2.5">
                    <div className="text-[12.5px] font-medium text-heritage-ink">{item.name}</div>
                    <div className="tabular-nums text-[11px] text-heritage-muted">
                      {item.poi_id}
                    </div>
                  </TableCell>
                  <TableCell className="align-top py-2.5 text-right tabular-nums text-[12.5px] font-medium">
                    {item.interest.toFixed(2)}
                  </TableCell>
                  <TableCell className="align-top py-2.5">
                    <Badge
                      variant={getBadgeVariant(item.reason_code)}
                      className={`text-[11px] ${
                        isAmber
                          ? "border-colonial-ochre/40 bg-colonial-ochre-soft text-colonial-ochre"
                          : ""
                      }`}
                    >
                      {meta?.label ?? item.reason_code}
                    </Badge>
                  </TableCell>
                  <TableCell className="align-top py-2.5 text-[12px] leading-snug text-heritage-muted">
                    {item.reason_text}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
