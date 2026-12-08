import { Badge } from "@usalyt/ui/badge";
import { Button } from "@usalyt/ui/button";
import { Spinner } from "@usalyt/ui/spinner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@usalyt/ui/table";
import { Award, Play } from "lucide-react";
import { DEMO_COMPARE_PRESETS } from "@/data/presets";
import { formatUsd } from "@/lib/format";
import { useSessionStore } from "@/store/useSessionStore";
import type { SolverName } from "@/types/api";

const SOLVER_BAR_COLOR: Record<SolverName, string> = {
  branch_and_bound: "bg-colonial-cobalt",
  ortools: "bg-signal-teal",
  greedy: "bg-colonial-ochre",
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
      {/* Deterministic preset runner */}
      <div className="rounded-lg border border-border bg-white p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-[13px] font-semibold text-heritage-ink">
              Simulador determinista de escenarios (sin API key)
            </h3>
            <p className="text-[11.5px] text-heritage-muted">
              Compara heurística voraz, Branch-and-Bound exacto y Google OR-Tools directamente sobre{" "}
              <code className="rounded bg-heritage-stone px-1 py-0.5 text-[11px]">
                POST /api/routes/compare
              </code>
              .
            </p>
          </div>
          {isComparing && (
            <div className="inline-flex items-center gap-1.5 text-[12px] text-colonial-cobalt">
              <Spinner size="sm" variant="primary" />
              <span>Calculando...</span>
            </div>
          )}
        </div>

        <div className="mt-2.5 flex flex-wrap gap-1.5">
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
                className="text-[11.5px]"
              >
                {preset.label}
              </Button>
            );
          })}
        </div>

        {selectedPreset && (
          <p className="mt-2 text-[12px] text-heritage-muted">{selectedPreset.description}</p>
        )}
      </div>

      {comparison.length === 0 ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed border-border bg-white p-5">
          <p className="max-w-[60ch] text-[12.5px] leading-relaxed text-heritage-muted">
            Aún no hay métricas comparativas en esta sesión. Ejecuta el escenario de demostración
            para evaluar la brecha de optimalidad entre los tres algoritmos y generar el mapa
            Folium.
          </p>
          <Button
            type="button"
            size="sm"
            disabled={isComparing}
            onClick={() => void runComparePreset("wednesday-classic")}
            className="gap-1.5 text-[12px]"
          >
            <Play className="h-3.5 w-3.5" />
            Simular escenario demo (sin API key)
          </Button>
        </div>
      ) : (
        <>
          {/* Exact comparison table */}
          <div className="overflow-hidden rounded-lg border border-border bg-white">
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="text-[12px]">Algoritmo</TableHead>
                    <TableHead className="text-right text-[12px]">Interés</TableHead>
                    <TableHead className="text-right text-[12px]">Brecha</TableHead>
                    <TableHead className="text-right text-[12px]">Paradas</TableHead>
                    <TableHead className="text-right text-[12px]">Duración</TableHead>
                    <TableHead className="text-right text-[12px]">Entradas</TableHead>
                    <TableHead className="text-right text-[12px]">Taxi</TableHead>
                    <TableHead className="text-right text-[12px]">Cómputo</TableHead>
                    {activePresetId && (
                      <TableHead className="text-right text-[12px]">Mapa</TableHead>
                    )}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {comparison.map((row) => {
                    const isOptimal = Math.abs(row.optimality_gap_pct) < 0.01;
                    const isCurrentMapped = itinerary?.solver === row.solver;
                    return (
                      <TableRow
                        key={row.solver}
                        className={isCurrentMapped ? "bg-colonial-cobalt-soft/45" : ""}
                      >
                        <TableCell className="py-2.5">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span
                              className={`h-2.5 w-2.5 shrink-0 rounded-full ${SOLVER_BAR_COLOR[row.solver]}`}
                            />
                            <span className="text-[12.5px] font-medium text-heritage-ink">
                              {row.label}
                            </span>
                            {isOptimal && (
                              <Badge variant="pulse-green" className="gap-1 text-[10.5px]">
                                <Award className="h-2.5 w-2.5" />
                                Óptimo
                              </Badge>
                            )}
                          </div>
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-[12.5px] font-semibold">
                          {row.total_interest.toFixed(2)}
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-[12px] text-heritage-muted">
                          {isOptimal ? "0.0%" : `-${row.optimality_gap_pct.toFixed(1)}%`}
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-[12px]">
                          {row.stop_count}
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-[12px]">
                          {Math.round(row.used_min)} min
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-[12px]">
                          {formatUsd(row.entry_cost_usd_per_person)}
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-[12px]">
                          {formatUsd(row.transport_cost_usd)}
                        </TableCell>
                        <TableCell className="py-2.5 text-right tabular-nums text-[12px] text-heritage-muted">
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
            </div>
          </div>

          {/* Horizontal comparative metric bars */}
          <div className="grid gap-3 md:grid-cols-2">
            <div className="space-y-2.5 rounded-lg border border-border bg-white p-3.5">
              <p className="text-[12px] font-semibold text-heritage-ink">
                Interés total acumulado (mayor es mejor)
              </p>
              {comparison.map((row) => {
                const pct = Math.max(4, Math.round((row.total_interest / maxInterest) * 100));
                return (
                  <div key={row.solver} className="space-y-1">
                    <div className="flex items-center justify-between text-[11.5px]">
                      <span className="truncate text-heritage-muted">{row.label}</span>
                      <span className="tabular-nums font-semibold text-heritage-ink">
                        {row.total_interest.toFixed(2)}
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-heritage-stone">
                      <div
                        className={`h-full rounded-full transition-all duration-300 ${SOLVER_BAR_COLOR[row.solver]}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="space-y-2.5 rounded-lg border border-border bg-white p-3.5">
              <p className="text-[12px] font-semibold text-heritage-ink">
                Tiempo de resolución (milisegundos)
              </p>
              {comparison.map((row) => {
                const pct = Math.max(4, Math.round((row.solve_time_ms / maxSolveMs) * 100));
                return (
                  <div key={row.solver} className="space-y-1">
                    <div className="flex items-center justify-between text-[11.5px]">
                      <span className="truncate text-heritage-muted">{row.label}</span>
                      <span className="tabular-nums font-medium text-heritage-ink">
                        {row.solve_time_ms.toFixed(2)} ms
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-heritage-stone">
                      <div
                        className={`h-full rounded-full opacity-80 transition-all duration-300 ${SOLVER_BAR_COLOR[row.solver]}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
