import { Badge } from "@usalyt/ui/badge";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@usalyt/ui/resizable";
import { Toaster } from "@usalyt/ui/sonner";
import { Map as MapIcon, MessageSquare } from "lucide-react";
import { useEffect, useSyncExternalStore } from "react";
import { ChatPanel } from "@/components/ChatPanel";
import { HeaderBar } from "@/components/HeaderBar";
import { PoiDrawer } from "@/components/PoiDrawer";
import { WorkspaceRightPane } from "@/components/WorkspaceRightPane";
import { useSessionStore } from "@/store/useSessionStore";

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
    <div className="flex h-dvh w-full flex-col overflow-hidden bg-heritage-parchment text-heritage-ink">
      <HeaderBar />

      {!isDesktop && (
        <nav
          aria-label="Cambiar vista móvil"
          className="grid shrink-0 grid-cols-2 border-b border-border bg-white p-1.5"
        >
          <button
            type="button"
            onClick={() => setMobilePane("chat")}
            className={`inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-md text-[13px] font-medium transition-colors ${
              mobilePane === "chat"
                ? "bg-colonial-cobalt text-white"
                : "text-heritage-muted hover:text-heritage-ink"
            }`}
          >
            <MessageSquare className="h-4 w-4" />
            <span>Chat</span>
          </button>

          <button
            type="button"
            onClick={() => setMobilePane("map")}
            className={`inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-md text-[13px] font-medium transition-colors ${
              mobilePane === "map"
                ? "bg-colonial-cobalt text-white"
                : "text-heritage-muted hover:text-heritage-ink"
            }`}
          >
            <MapIcon className="h-4 w-4" />
            <span>Mapa y ruta</span>
            {stopCount > 0 && (
              <Badge
                variant={mobilePane === "map" ? "secondary" : "cobalt"}
                className="h-4 px-1.5 tabular-nums text-[10px]"
              >
                {stopCount}
              </Badge>
            )}
          </button>
        </nav>
      )}

      <main className="min-h-0 flex-1 overflow-hidden">
        {isDesktop ? (
          <ResizablePanelGroup direction="horizontal" className="h-full w-full">
            <ResizablePanel defaultSize={38} minSize={26} maxSize={54}>
              <ChatPanel />
            </ResizablePanel>
            <ResizableHandle withHandle className="bg-border" />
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
