import { Alert, AlertDescription } from "@usalyt/ui/alert";
import { Badge } from "@usalyt/ui/badge";
import { EmptyStateBlock } from "@usalyt/ui/blocks/empty-state-block";
import { Card, CardContent, CardHeader } from "@usalyt/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@usalyt/ui/table";
import { CheckCircle2, FilterX } from "lucide-react";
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
      <EmptyStateBlock
        icon={<FilterX className="h-5 w-5" />}
        title="Sin candidatos descartados"
        description="Cuando generes una ruta, aquí aparecerá el registro transparente de cada candidato omitido y la regla exacta que motivó su descarte."
      />
    );
  }

  if (itinerary.excluded.length === 0) {
    return (
      <Alert variant="success">
        <CheckCircle2 className="h-4 w-4" />
        <AlertDescription>
          Todos los atractivos candidatos evaluados fueron incluidos en el itinerario.
        </AlertDescription>
      </Alert>
    );
  }

  return (
    <Card className="overflow-hidden">
      <CardHeader className="flex-row items-center justify-between border-b border-border bg-muted/40 px-3.5 py-2 text-xs text-muted-foreground">
        <span>
          Candidatos descartados por restricciones de horario, acceso o presupuesto (
          {itinerary.excluded.length})
        </span>
        <span className="hidden sm:inline">Pulsa una fila para ver la ficha</span>
      </CardHeader>

      <CardContent className="overflow-x-auto p-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-[220px]">Atractivo</TableHead>
              <TableHead className="w-[82px] text-right">Interés</TableHead>
              <TableHead className="w-[180px]">Motivo</TableHead>
              <TableHead>Explicación</TableHead>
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
                    isHovered ? "bg-accent/60" : ""
                  }`}
                >
                  <TableCell className="py-2.5 align-top">
                    <div className="text-[12.5px] font-medium text-foreground">{item.name}</div>
                    <div className="tabular-nums text-[11px] text-muted-foreground">
                      {item.poi_id}
                    </div>
                  </TableCell>
                  <TableCell className="py-2.5 text-right align-top tabular-nums text-[12.5px] font-medium">
                    {item.interest.toFixed(2)}
                  </TableCell>
                  <TableCell className="py-2.5 align-top">
                    <Badge
                      variant={getBadgeVariant(item.reason_code)}
                      className={
                        isAmber
                          ? "border-amber-signal/40 bg-amber-signal/10 text-amber-signal-foreground"
                          : undefined
                      }
                    >
                      {meta?.label ?? item.reason_code}
                    </Badge>
                  </TableCell>
                  <TableCell className="py-2.5 align-top text-xs leading-snug text-muted-foreground">
                    {item.reason_text}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}
