import { Badge } from "@usalyt/ui/badge";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@usalyt/ui/resizable";
import { ScrollArea } from "@usalyt/ui/scroll-area";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@usalyt/ui/tabs";
import { BarChart3, BookOpen, FilterX, Route } from "lucide-react";
import { CatalogPanel } from "@/components/CatalogPanel";
import { ExcludedList } from "@/components/ExcludedList";
import { ItineraryTimeline } from "@/components/ItineraryTimeline";
import { MapView } from "@/components/MapView";
import { SolverComparison } from "@/components/SolverComparison";
import { type DetailTab, useSessionStore } from "@/store/useSessionStore";

interface WorkspaceRightPaneProps {
  compact?: boolean;
}

function DetailTabsDeck() {
  const activeTab = useSessionStore((s) => s.activeTab);
  const setActiveTab = useSessionStore((s) => s.setActiveTab);
  const itinerary = useSessionStore((s) => s.itinerary);
  const comparison = useSessionStore((s) => s.comparison);
  const catalogCount = useSessionStore((s) => s.catalog.length);

  const stopsCount = itinerary?.stops.length ?? 0;
  const excludedCount = itinerary?.excluded.length ?? 0;

  return (
    <Tabs
      value={activeTab}
      onValueChange={(val) => setActiveTab(val as DetailTab)}
      className="flex h-full min-h-0 flex-col bg-heritage-parchment"
    >
      <div className="shrink-0 bg-white px-4 pt-1">
        <TabsList className="w-full gap-1 border-b border-border">
          <TabsTrigger value="itinerary" className="gap-1.5 text-[12.5px] font-medium">
            <Route className="h-3.5 w-3.5" />
            <span>Itinerario</span>
            {stopsCount > 0 && (
              <Badge variant="cobalt" className="ml-0.5 h-4 px-1.5 tabular-nums text-[10px]">
                {stopsCount}
              </Badge>
            )}
          </TabsTrigger>

          <TabsTrigger value="excluded" className="gap-1.5 text-[12.5px] font-medium">
            <FilterX className="h-3.5 w-3.5" />
            <span>Descartados</span>
            {excludedCount > 0 && (
              <Badge variant="neutral" className="ml-0.5 h-4 px-1.5 tabular-nums text-[10px]">
                {excludedCount}
              </Badge>
            )}
          </TabsTrigger>

          <TabsTrigger value="comparison" className="gap-1.5 text-[12.5px] font-medium">
            <BarChart3 className="h-3.5 w-3.5" />
            <span>Comparativa</span>
            {comparison.length > 0 && (
              <Badge variant="neutral" className="ml-0.5 h-4 px-1.5 tabular-nums text-[10px]">
                {comparison.length}
              </Badge>
            )}
          </TabsTrigger>

          <TabsTrigger value="catalog" className="gap-1.5 text-[12.5px] font-medium">
            <BookOpen className="h-3.5 w-3.5" />
            <span>Catálogo</span>
            <Badge variant="outline" className="ml-0.5 h-4 px-1.5 tabular-nums text-[10px]">
              {catalogCount || 48}
            </Badge>
          </TabsTrigger>
        </TabsList>
      </div>

      <ScrollArea className="min-h-0 flex-1">
        <div className="p-4">
          <TabsContent value="itinerary" className="mt-0">
            <ItineraryTimeline />
          </TabsContent>
          <TabsContent value="excluded" className="mt-0">
            <ExcludedList />
          </TabsContent>
          <TabsContent value="comparison" className="mt-0">
            <SolverComparison />
          </TabsContent>
          <TabsContent value="catalog" className="mt-0">
            <CatalogPanel />
          </TabsContent>
        </div>
      </ScrollArea>
    </Tabs>
  );
}

export function WorkspaceRightPane({ compact = false }: WorkspaceRightPaneProps) {
  if (compact) {
    return (
      <section aria-label="Mapa e inspección de ruta" className="flex h-full min-h-0 flex-col">
        <div className="h-[44%] min-h-[240px] shrink-0">
          <MapView />
        </div>
        <div className="min-h-0 flex-1">
          <DetailTabsDeck />
        </div>
      </section>
    );
  }

  return (
    <section aria-label="Mapa e inspección de ruta" className="h-full min-h-0 w-full">
      <ResizablePanelGroup direction="vertical" className="h-full w-full">
        <ResizablePanel defaultSize={52} minSize={28} maxSize={76}>
          <MapView />
        </ResizablePanel>
        <ResizableHandle withHandle className="bg-border" />
        <ResizablePanel defaultSize={48} minSize={24}>
          <DetailTabsDeck />
        </ResizablePanel>
      </ResizablePanelGroup>
    </section>
  );
}
