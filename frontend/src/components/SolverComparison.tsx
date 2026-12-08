import { Badge } from "@usalyt/ui/badge";
import { EmptyStateBlock } from "@usalyt/ui/blocks/empty-state-block";
import { Button } from "@usalyt/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@usalyt/ui/card";
import { Progress } from "@usalyt/ui/progress";
import { Spinner } from "@usalyt/ui/spinner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@usalyt/ui/table";
import { Award, BarChart3 } from "lucide-react";
import { DEMO_COMPARE_PRESETS } from "@/data/presets";
import { formatUsd } from "@/lib/format";
import { useSessionStore } from "@/store/useSessionStore";
import type { SolverName } from "@/types/api";

const SOLVER_DOT_CLASS: Record<SolverName, string> = {
  branch_and_bound: "bg-primary",
  ortools: "bg-signal-teal",
  greedy: "bg-amber-signal",
};

const SOLVER_PROGRESS_VARIANT: Record<SolverName, "default" | "success" | "warning"> = {
  branch_and_bound: "default",
  ortools: "success",
  greedy: "warning",
};

export function SolverComparison() {
  const comparison = useSessionStore((s) => s.comparison);
  const itinerary = useSessionStore((s) => s.itinerary);
  const activePresetId = useSessionStore((s) => s.activePresetId);
  const isComparing = useSessionStore((s) => s.isComparing);
  const runComparePreset = useSessionStore((s) => s.runComparePreset);

  const selectedPreset = DEMO_COMPARE_PRESETS.find((p) => p.id === activePresetId) ?? null;

  const maxInterest = Math.max(...comparison.map((c) => c.total_interest), 0.01);
  const maxSolveMs = Math.max(...comparison.map((c) => c.solve_time_ms), 0.1);

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex-row flex-wrap items-start justify-between gap-2 p-3.5 pb-2.5">
          <div className="space-y-0.5">
            <CardTitle className="text-[13px]">
              Simulador determinista de escenarios (sin API key)
            </CardTitle>
            <CardDescription className="text-xs">
              Compara heurística voraz, Branch-and-Bound exacto y Google OR-Tools directamente sobre{" "}
              <code className="rounded bg-muted px-1 py-0.5 font-mono text-[11px]">
                POST /api/routes/compare
              </code>
              .
            </CardDescription>
          </div>
          {isComparing && (
            <div className="inline-flex items-center gap-1.5 text-xs text-primary">
              <Spinner size="sm" variant="primary" />
              <span>Calculando...</span>
            </div>
          )}
        </CardHeader>

        <CardContent className="space-y-2 p-3.5 pt-0">
          <div className="flex flex-wrap gap-1.5">
            {DEMO_COMPARE_PRESETS.map((preset) => {
              const isActive = preset.id === activePresetId;
              return (
                <Button
                  key={preset.id}
                  type="button"
                  size="sm"
                  variant={isActive ? "default" : "outline"}
                  disabled={isComparing}
                  onClick={() => void runComparePreset(preset.id)}
                >
                  {preset.label}
                </Button>
              );
            })}
          </div>

          {selectedPreset && (
            <p className="text-xs text-muted-foreground">{selectedPreset.description}</p>
          )}
        </CardContent>
      </Card>

      {comparison.length === 0 ? (
        <EmptyStateBlock
          icon={<BarChart3 className="h-5 w-5" />}
          title="Sin métricas comparativas todavía"
          description="Ejecuta el escenario de demostración para evaluar la brecha de optimalidad entre los tres algoritmos y generar el mapa Folium."
          actionLabel={isComparing ? "Calculando..." : "Simular escenario demo (sin API key)"}
          onAction={() => {
            if (!isComparing) void runComparePreset("wednesday-classic");
          }}
        />
      ) : (
        <>
          <Card className="overflow-hidden">
            <CardContent className="overflow-x-auto p-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Algoritmo</TableHead>
                    <TableHead className="text-right">Interés</TableHead>
                    <TableHead className="text-right">Brecha</TableHead>
                    <TableHead className="text-right">Paradas</TableHead>
                    <TableHead className="text-right">Duración</TableHead>
                    <TableHead className="text-right">Entradas</TableHead>
                    <TableHead className="text-right">Taxi</TableHead>
                    <TableHead className="text-right">Cómputo</TableHead>
                    {activePresetId && <TableHead className="text-right">Mapa</TableHead>}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {comparison.map((row) => {
                    const isOptimal = Math.abs(row.optimality_gap_pct) < 0.01;
                    const isCurrentMapped = itinerary?.solver === row.solver;
                    return (
                      <TableRow
                        key={row.solver}
                        className={isCurrentMapped ? "bg-primary/5" : undefined}
                      >
                        <TableCell className="py-2.5">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span
                              className={`h-2.5 w-2.5 shrink-0 rounded-full ${SOLVER_DOT_CLASS[row.solver]}`}
                            />
                            <span className="text-[12.5px] font-medium text-foreground">
                              {row.label}
                            </span>
                            {isOptimal && (
                              <Badge variant="pulse-green" className="gap-1">
                                <Award className="h-2.5 w-2.5" />
                                Óptimo
                              </Badge>
                            )}
                          </div>
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-[12.5px] font-semibold">
                          {row.total_interest.toFixed(2)}
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-xs text-muted-foreground">
                          {isOptimal ? "0.0%" : `-${row.optimality_gap_pct.toFixed(1)}%`}
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-xs">
                          {row.stop_count}
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-xs">
                          {Math.round(row.used_min)} min
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-xs">
                          {formatUsd(row.entry_cost_usd_per_person)}
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-xs">
                          {formatUsd(row.transport_cost_usd)}
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-xs text-muted-foreground">
                          {row.solve_time_ms.toFixed(1)} ms
                          <div className="text-[10.5px]">{row.states_evaluated} est.</div>
                        </TableCell>
                        {activePresetId && (
                          <TableCell className="py-2.5 text-right">
                            <Button
                              type="button"
                              size="sm"
                              variant={isCurrentMapped ? "secondary" : "outline"}
                              disabled={isComparing || isCurrentMapped}
                              onClick={() => void runComparePreset(activePresetId, row.solver)}
                              className="h-7 px-2 text-[11px]"
                            >
                              {isCurrentMapped ? "Activo" : "Ver ruta"}
                            </Button>
                          </TableCell>
                        )}
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </CardContent>
          </Card>

          <div className="grid gap-3 md:grid-cols-2">
            <Card>
              <CardHeader className="p-3.5 pb-2">
                <CardTitle className="text-xs">Interés total acumulado (mayor es mejor)</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 p-3.5 pt-0">
                {comparison.map((row) => {
                  const pct = Math.max(4, Math.round((row.total_interest / maxInterest) * 100));
                  return (
                    <div key={row.solver} className="space-y-1">
                      <div className="flex items-center justify-between text-[11.5px]">
                        <span className="truncate text-muted-foreground">{row.label}</span>
                        <span className="tabular-nums font-semibold text-foreground">
                          {row.total_interest.toFixed(2)}
                        </span>
                      </div>
                      <Progress
                        size="sm"
                        value={pct}
                        variant={SOLVER_PROGRESS_VARIANT[row.solver]}
                      />
                    </div>
                  );
                })}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="p-3.5 pb-2">
                <CardTitle className="text-xs">Tiempo de resolución (milisegundos)</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 p-3.5 pt-0">
                {comparison.map((row) => {
                  const pct = Math.max(4, Math.round((row.solve_time_ms / maxSolveMs) * 100));
                  return (
                    <div key={row.solver} className="space-y-1">
                      <div className="flex items-center justify-between text-[11.5px]">
                        <span className="truncate text-muted-foreground">{row.label}</span>
                        <span className="tabular-nums font-medium text-foreground">
                          {row.solve_time_ms.toFixed(2)} ms
                        </span>
                      </div>
                      <Progress
                        size="sm"
                        value={pct}
                        variant={SOLVER_PROGRESS_VARIANT[row.solver]}
                      />
                    </div>
                  );
                })}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
