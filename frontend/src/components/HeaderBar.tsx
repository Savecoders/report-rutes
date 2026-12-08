import { Badge } from "@usalyt/ui/badge";
import { Button } from "@usalyt/ui/button";
import { Separator } from "@usalyt/ui/separator";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@usalyt/ui/tooltip";
import { BookmarkCheck, Compass, RefreshCw, RotateCcw } from "lucide-react";
import { useSessionStore } from "@/store/useSessionStore";

export function HeaderBar() {
  const health = useSessionStore((s) => s.health);
  const healthStatus = useSessionStore((s) => s.healthStatus);
  const healthError = useSessionStore((s) => s.healthError);
  const reservationsCount = useSessionStore((s) => s.reservationsCount);
  const isStreaming = useSessionStore((s) => s.isStreaming);
  const resetSession = useSessionStore((s) => s.resetSession);
  const refreshHealth = useSessionStore((s) => s.refreshHealth);

  const inBboxCount = health?.catalog_in_bbox ?? 48;

  return (
    <TooltipProvider delay={200}>
      <header className="flex h-[54px] shrink-0 items-center justify-between gap-3 border-b border-border bg-white px-4">
        <div className="flex min-w-0 items-center gap-2.5">
          <div
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-colonial-cobalt text-white"
            aria-hidden="true"
          >
            <Compass className="h-4 w-4" />
          </div>
          <div className="min-w-0 leading-tight">
            <h1 className="font-display truncate text-[18px] font-semibold tracking-[-0.01em] text-heritage-ink">
              Ruta Patrimonial Quito
            </h1>
            <p className="hidden truncate text-[11.5px] text-heritage-muted sm:block">
              Centro Histórico · Planificador peatonal OPTW
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div className="hidden items-center gap-1.5 md:flex">
            {healthStatus === "offline" ? (
              <Tooltip>
                <TooltipTrigger
                  render={
                    <button
                      type="button"
                      aria-label="Reintentar conexión con la API"
                      onClick={() => void refreshHealth()}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-coral-red/30 bg-coral-red/10 px-2.5 py-1 text-[11.5px] font-medium text-coral-red-foreground transition-colors hover:bg-coral-red/15"
                    />
                  }
                >
                  <span className="h-1.5 w-1.5 rounded-full bg-coral-red" />
                  <span>API sin conexión</span>
                  <RefreshCw className="h-3 w-3" />
                </TooltipTrigger>
                <TooltipContent>
                  {healthError ?? "Inicia el servidor FastAPI en http://127.0.0.1:8000."}
                </TooltipContent>
              </Tooltip>
            ) : (
              <>
                <Tooltip>
                  <TooltipTrigger
                    render={
                      <span className="inline-flex">
                        <Badge
                          variant={health?.llm_ready ? "pulse-green" : "outline"}
                          className="gap-1.5 text-[11.5px] font-medium"
                        >
                          <span
                            className={`h-1.5 w-1.5 rounded-full ${
                              health?.llm_ready
                                ? "bg-pulse-green"
                                : healthStatus === "loading"
                                  ? "bg-muted-foreground"
                                  : "bg-colonial-ochre"
                            }`}
                          />
                          {health?.llm_ready
                            ? "LLM activo"
                            : healthStatus === "loading"
                              ? "Conectando"
                              : "LLM sin clave"}
                        </Badge>
                      </span>
                    }
                  />
                  <TooltipContent>
                    {health
                      ? health.llm_ready
                        ? `Modelo: ${health.chat_model} (${health.checkpointer_backend})`
                        : "Sin GOOGLE_API_KEY. Usa el simulador determinista de solvers."
                      : "Verificando estado del servidor..."}
                  </TooltipContent>
                </Tooltip>

                <Tooltip>
                  <TooltipTrigger
                    render={
                      <span className="inline-flex">
                        <Badge
                          variant={health?.chroma_ready ? "signal-teal" : "neutral"}
                          className="gap-1.5 text-[11.5px] font-medium"
                        >
                          <span
                            className={`h-1.5 w-1.5 rounded-full ${
                              health?.chroma_ready ? "bg-signal-teal" : "bg-muted-foreground/60"
                            }`}
                          />
                          Chroma
                        </Badge>
                      </span>
                    }
                  />
                  <TooltipContent>
                    {health?.chroma_ready
                      ? `Embeddings activos (${health.embedding_model})`
                      : "Colecciones Chroma no cargadas; búsqueda léxica/determinista disponible."}
                  </TooltipContent>
                </Tooltip>

                <Tooltip>
                  <TooltipTrigger
                    render={
                      <span className="inline-flex">
                        <Badge variant="cobalt" className="tabular-nums text-[11.5px] font-medium">
                          {inBboxCount} atractivos
                        </Badge>
                      </span>
                    }
                  />
                  <TooltipContent>
                    {health
                      ? `${health.catalog_in_bbox} atractivos en cobertura peatonal (${health.catalog_historic_center} en Centro Histórico, ${health.catalog_total} fichas totales).`
                      : "Catálogo Geoportal Quito."}
                  </TooltipContent>
                </Tooltip>
              </>
            )}

            {reservationsCount > 0 && (
              <Badge variant="outline" className="gap-1 tabular-nums text-[11.5px] font-medium">
                <BookmarkCheck className="h-3.5 w-3.5 text-colonial-cobalt" />
                {reservationsCount} {reservationsCount === 1 ? "reserva" : "reservas"}
              </Badge>
            )}
          </div>

          <Separator orientation="vertical" className="hidden h-5 md:block" />

          <Button
            variant="outline"
            size="sm"
            onClick={() => void resetSession()}
            disabled={isStreaming}
            className="gap-1.5 text-[12.5px]"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Nueva sesión</span>
            <span className="sm:hidden">Reiniciar</span>
          </Button>
        </div>
      </header>
    </TooltipProvider>
  );
}
