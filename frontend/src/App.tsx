import { Badge } from "@usalyt/ui/badge";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@usalyt/ui/resizable";
import { Toaster } from "@usalyt/ui/sonner";
import { Tabs, TabsList, TabsTrigger } from "@usalyt/ui/tabs";
import { Map as MapIcon, MessageSquare } from "lucide-react";
import { useEffect, useSyncExternalStore } from "react";
import { ChatPanel } from "@/components/ChatPanel";
import { HeaderBar } from "@/components/HeaderBar";
import { PoiDrawer } from "@/components/PoiDrawer";
import { WorkspaceRightPane } from "@/components/WorkspaceRightPane";
import { type MobilePane, useSessionStore } from "@/store/useSessionStore";

const DESKTOP_MEDIA_QUERY = "(min-width: 1024px)";

function subscribeDesktop(onChange: () => void): () => void {
  const mq = window.matchMedia(DESKTOP_MEDIA_QUERY);
  mq.addEventListener("change", onChange);
  return () => mq.removeEventListener("change", onChange);
}

function getDesktopSnapshot(): boolean {
  return window.matchMedia(DESKTOP_MEDIA_QUERY).matches;
}

function useIsDesktop(): boolean {
  return useSyncExternalStore(subscribeDesktop, getDesktopSnapshot, () => true);
}

export function App() {
  const isDesktop = useIsDesktop();
  const bootstrap = useSessionStore((s) => s.bootstrap);
  const mobilePane = useSessionStore((s) => s.mobilePane);
  const setMobilePane = useSessionStore((s) => s.setMobilePane);
  const stopCount = useSessionStore((s) => s.itinerary?.stops.length ?? 0);

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  return (
    <div className="flex h-dvh w-full flex-col overflow-hidden bg-background text-foreground">
      <HeaderBar />

      {!isDesktop && (
        <div className="shrink-0 border-b border-border bg-card px-2 py-1.5">
          <Tabs value={mobilePane} onValueChange={(v) => setMobilePane(v as MobilePane)}>
            <TabsList className="grid w-full grid-cols-2">
              <TabsTrigger value="chat" className="gap-1.5">
                <MessageSquare className="h-4 w-4" />
                <span>Chat</span>
              </TabsTrigger>
              <TabsTrigger value="map" className="gap-1.5">
                <MapIcon className="h-4 w-4" />
                <span>Mapa y ruta</span>
                {stopCount > 0 && (
                  <Badge variant="secondary" className="h-4 px-1.5 tabular-nums text-[10px]">
                    {stopCount}
                  </Badge>
                )}
              </TabsTrigger>
            </TabsList>
          </Tabs>
        </div>
      )}

      <main className="min-h-0 flex-1 overflow-hidden">
        {isDesktop ? (
          <ResizablePanelGroup direction="horizontal" className="h-full w-full">
            <ResizablePanel defaultSize={38} minSize={26} maxSize={54}>
              <ChatPanel />
            </ResizablePanel>
            <ResizableHandle withHandle />
            <ResizablePanel defaultSize={62} minSize={46}>
              <WorkspaceRightPane />
            </ResizablePanel>
          </ResizablePanelGroup>
        ) : mobilePane === "chat" ? (
          <ChatPanel />
        ) : (
          <WorkspaceRightPane compact />
        )}
      </main>

      <PoiDrawer />
      <Toaster position="bottom-right" richColors closeButton />
    </div>
  );
}

export default App;
