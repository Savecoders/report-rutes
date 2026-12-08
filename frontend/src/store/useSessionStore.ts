import { toast } from "@usalyt/ui/sonner";
import { create } from "zustand";
import { DEMO_COMPARE_PRESETS } from "@/data/presets";
import {
  deleteSession,
  fetchHealth,
  fetchPoiById,
  fetchPois,
  fetchReservations,
  fetchSessionState,
  postCompareRoutes,
  streamChatTurn,
} from "@/lib/api";
import { formatClockNow, generateThreadId } from "@/lib/format";
import type {
  ActiveToolStatus,
  ChatMessage,
  DisambiguationOption,
  HealthResponse,
  ItineraryGeoJson,
  ItineraryResult,
  PoiRecord,
  SolverName,
  SolverSummary,
} from "@/types/api";

export type DetailTab = "itinerary" | "excluded" | "comparison" | "catalog";
export type MobilePane = "chat" | "map";

const STORAGE_THREAD_KEY = "ruta_patrimonial_thread_id";

function getInitialThreadId(): string {
  try {
    const saved = window.sessionStorage.getItem(STORAGE_THREAD_KEY);
    if (saved && /^[a-zA-Z0-9_-]{1,64}$/.test(saved)) {
      return saved;
    }
    const created = generateThreadId();
    window.sessionStorage.setItem(STORAGE_THREAD_KEY, created);
    return created;
  } catch {
    return generateThreadId();
  }
}

function persistThreadId(threadId: string): void {
  try {
    window.sessionStorage.setItem(STORAGE_THREAD_KEY, threadId);
  } catch {
    // Ignore storage quota or restricted context
  }
}

let activeAbortController: AbortController | null = null;
let messageCounter = 0;

function nextMessageId(prefix: string): string {
  messageCounter += 1;
  return `${prefix}_${Date.now()}_${messageCounter}`;
}

export interface SessionStore {
  threadId: string;
  health: HealthResponse | null;
  healthStatus: "loading" | "online" | "offline";
  healthError: string | null;
  catalog: PoiRecord[];
  catalogLoading: boolean;
  reservationsCount: number;

  messages: ChatMessage[];
  isStreaming: boolean;
  activeTools: ActiveToolStatus[];
  wheelchairMode: boolean;
  rainMode: boolean;

  itinerary: ItineraryResult | null;
  geojson: ItineraryGeoJson | null;
  comparison: SolverSummary[];
  pendingDisambiguation: DisambiguationOption[];
  reservations: Record<string, string | number>[];
  foliumUrl: string | null;
  activePresetId: string | null;
  isComparing: boolean;

  showExcludedOnMap: boolean;
  hoveredPoiId: string | null;
  selectedPoiId: string | null;
  selectedPoi: PoiRecord | null;
  isLoadingPoi: boolean;
  activeTab: DetailTab;
  mobilePane: MobilePane;

  bootstrap: () => Promise<void>;
  refreshHealth: () => Promise<void>;
  sendMessage: (params: {
    message: string;
    imageFile?: File | null;
    imagePreviewUrl?: string;
    overrideWheelchair?: boolean;
    overrideRain?: boolean;
  }) => Promise<void>;
  abortStream: () => void;
  runComparePreset: (presetId: string, solver?: SolverName) => Promise<void>;
  resetSession: () => Promise<void>;
  setWheelchairMode: (value: boolean) => void;
  setRainMode: (value: boolean) => void;
  setShowExcludedOnMap: (value: boolean) => void;
  setHoveredPoiId: (poiId: string | null) => void;
  openPoiDrawer: (poiId: string) => Promise<void>;
  closePoiDrawer: () => void;
  setActiveTab: (tab: DetailTab) => void;
  setMobilePane: (pane: MobilePane) => void;
}

export const useSessionStore = create<SessionStore>((set, get) => ({
  threadId: getInitialThreadId(),
  health: null,
  healthStatus: "loading",
  healthError: null,
  catalog: [],
  catalogLoading: false,
  reservationsCount: 0,

  messages: [],
  isStreaming: false,
  activeTools: [],
  wheelchairMode: false,
  rainMode: false,

  itinerary: null,
  geojson: null,
  comparison: [],
  pendingDisambiguation: [],
  reservations: [],
  foliumUrl: null,
  activePresetId: null,
  isComparing: false,

  showExcludedOnMap: true,
  hoveredPoiId: null,
  selectedPoiId: null,
  selectedPoi: null,
  isLoadingPoi: false,
  activeTab: "itinerary",
  mobilePane: "chat",

  refreshHealth: async () => {
    try {
      const health = await fetchHealth();
      set({ health, healthStatus: "online", healthError: null });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "No se pudo conectar con la API.";
      set({ health: null, healthStatus: "offline", healthError: msg });
    }
  },

  bootstrap: async () => {
    const { threadId } = get();
    set({ healthStatus: "loading", catalogLoading: true });

    const [healthRes, poisRes, stateRes, reservationsRes] = await Promise.allSettled([
      fetchHealth(),
      fetchPois({ in_bbox: true }),
      fetchSessionState(threadId),
      fetchReservations(),
    ]);

    if (healthRes.status === "fulfilled") {
      set({ health: healthRes.value, healthStatus: "online", healthError: null });
    } else {
      const reason =
        healthRes.reason instanceof Error
          ? healthRes.reason.message
          : "API no disponible en http://127.0.0.1:8000.";
      set({ health: null, healthStatus: "offline", healthError: reason });
    }

    if (poisRes.status === "fulfilled") {
      set({ catalog: poisRes.value.items, catalogLoading: false });
    } else {
      set({ catalogLoading: false });
    }

    if (stateRes.status === "fulfilled") {
      const snap = stateRes.value;
      set({
        wheelchairMode: snap.wheelchair_mode,
        rainMode: snap.rain_mode,
        itinerary: snap.itinerary,
        geojson: snap.geojson,
        comparison: snap.comparison ?? [],
        pendingDisambiguation: snap.pending_disambiguation ?? [],
        reservations: snap.reservations ?? [],
        foliumUrl: snap.folium_url,
      });
    }

    if (reservationsRes.status === "fulfilled") {
      set({ reservationsCount: reservationsRes.value.total });
    }
  },

  sendMessage: async ({
    message,
    imageFile,
    imagePreviewUrl,
    overrideWheelchair,
    overrideRain,
  }) => {
    const state = get();
    if (state.isStreaming) return;

    const trimmed = message.trim();
    if (!trimmed && !imageFile) return;

    const effectiveWheelchair =
      overrideWheelchair !== undefined ? overrideWheelchair : state.wheelchairMode;
    const effectiveRain = overrideRain !== undefined ? overrideRain : state.rainMode;

    if (overrideWheelchair !== undefined || overrideRain !== undefined) {
      set({ wheelchairMode: effectiveWheelchair, rainMode: effectiveRain });
    }

    const userText =
      trimmed || "¿Qué lugar aparece en esta imagen? ¿Lo puedo agregar a mi itinerario?";

    const userMsg: ChatMessage = {
      id: nextMessageId("usr"),
      role: "user",
      content: userText,
      timestamp: formatClockNow(),
      imagePreviewUrl,
      imageName: imageFile?.name,
    };

    const assistantId = nextMessageId("ast");
    const assistantPlaceholder: ChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      timestamp: formatClockNow(),
      toolsUsed: [],
      isStreaming: true,
    };

    const controller = new AbortController();
    activeAbortController = controller;

    set((prev) => ({
      messages: [...prev.messages, userMsg, assistantPlaceholder],
      isStreaming: true,
      activeTools: [],
    }));

    try {
      await streamChatTurn({
        threadId: state.threadId,
        message: userText,
        imageFile,
        wheelchair: effectiveWheelchair,
        rain: effectiveRain,
        signal: controller.signal,
        onEvent: (ev) => {
          if (ev.event === "tool_start") {
            const entry: ActiveToolStatus = {
              tool: ev.data.tool,
              label: ev.data.label,
              status: "running",
            };
            set((prev) => ({
              activeTools: [...prev.activeTools.filter((t) => t.tool !== ev.data.tool), entry],
              messages: prev.messages.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      toolsUsed: [
                        ...(m.toolsUsed ?? []).filter((t) => t.tool !== ev.data.tool),
                        entry,
                      ],
                    }
                  : m
              ),
            }));
          } else if (ev.event === "tool_end") {
            const nextStatus: "done" | "error" = ev.data.ok ? "done" : "error";
            set((prev) => ({
              activeTools: prev.activeTools.map((t) =>
                t.tool === ev.data.tool ? { ...t, status: nextStatus } : t
              ),
              messages: prev.messages.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      toolsUsed: (m.toolsUsed ?? []).map((t) =>
                        t.tool === ev.data.tool ? { ...t, status: nextStatus } : t
                      ),
                    }
                  : m
              ),
            }));
          } else if (ev.event === "token") {
            set((prev) => ({
              messages: prev.messages.map((m) =>
                m.id === assistantId ? { ...m, content: m.content + ev.data.content } : m
              ),
            }));
          } else if (ev.event === "state") {
            const snap = ev.data;
            const prevStopCount = get().itinerary?.stops.length ?? 0;
            const nextStopCount = snap.itinerary?.stops.length ?? 0;
            set({
              wheelchairMode: snap.wheelchair_mode,
              rainMode: snap.rain_mode,
              itinerary: snap.itinerary,
              geojson: snap.geojson,
              comparison: snap.comparison ?? [],
              pendingDisambiguation: snap.pending_disambiguation ?? [],
              reservations: snap.reservations ?? [],
              foliumUrl: snap.folium_url,
              activePresetId: null,
              ...(nextStopCount > 0 && prevStopCount === 0 ? { activeTab: "itinerary" } : {}),
            });
            if (snap.reservations && snap.reservations.length > 0) {
              void fetchReservations()
                .then((res) => set({ reservationsCount: res.total }))
                .catch(() => {});
            }
          } else if (ev.event === "error") {
            set((prev) => ({
              messages: prev.messages.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      content: m.content || ev.data.message,
                      errorCode: ev.data.code,
                      isStreaming: false,
                    }
                  : m
              ),
            }));
            if (ev.data.code !== "missing_api_key") {
              toast.error(ev.data.message);
            }
          } else if (ev.event === "done") {
            set((prev) => ({
              isStreaming: false,
              activeTools: [],
              messages: prev.messages.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      isStreaming: false,
                      guardrail: ev.data.guardrail,
                    }
                  : m
              ),
            }));
          }
        },
      });

      set((prev) => ({
        isStreaming: false,
        activeTools: [],
        messages: prev.messages.map((m) =>
          m.id === assistantId ? { ...m, isStreaming: false } : m
        ),
      }));
    } catch (err) {
      const isAbort = err instanceof DOMException && err.name === "AbortError";
      const errMsg = isAbort
        ? "Respuesta detenida por el usuario."
        : err instanceof Error
          ? err.message
          : "No se pudo completar la consulta con el servidor.";
      set((prev) => ({
        isStreaming: false,
        activeTools: [],
        messages: prev.messages.map((m) =>
          m.id === assistantId
            ? {
                ...m,
                content: m.content || errMsg,
                errorCode: isAbort ? "aborted" : "network_error",
                isStreaming: false,
              }
            : m
        ),
      }));
      if (!isAbort) {
        toast.error(errMsg);
      }
    } finally {
      if (activeAbortController === controller) {
        activeAbortController = null;
      }
    }
  },

  abortStream: () => {
    if (activeAbortController) {
      activeAbortController.abort();
      activeAbortController = null;
    }
  },

  runComparePreset: async (presetId, solver = "branch_and_bound") => {
    const preset = DEMO_COMPARE_PRESETS.find((p) => p.id === presetId);
    if (!preset) return;

    const { threadId } = get();
    set({ isComparing: true, activePresetId: presetId });

    try {
      const response = await postCompareRoutes({
        ...preset.request,
        solver,
        thread_id: threadId,
      });

      set({
        itinerary: response.itinerary,
        geojson: response.geojson,
        comparison: response.comparison,
        foliumUrl: response.folium_url,
        wheelchairMode: Boolean(preset.request.wheelchair_mode),
        rainMode: Boolean(preset.request.rain_mode),
        pendingDisambiguation: [],
        isComparing: false,
        healthStatus: "online",
        healthError: null,
        mobilePane: "map",
      });

      toast.success(`Escenario cargado: ${preset.shortLabel}`);
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "No se pudo ejecutar la simulación determinista.";
      set({ isComparing: false });
      toast.error(msg);
    }
  },

  resetSession: async () => {
    const current = get().threadId;
    if (activeAbortController) {
      activeAbortController.abort();
      activeAbortController = null;
    }

    try {
      await deleteSession(current);
    } catch {
      // Backend might be offline; still reset local session cleanly
    }

    const freshId = generateThreadId();
    persistThreadId(freshId);

    set((prev) => {
      for (const m of prev.messages) {
        if (m.imagePreviewUrl?.startsWith("blob:")) {
          URL.revokeObjectURL(m.imagePreviewUrl);
        }
      }
      return {
        threadId: freshId,
        messages: [],
        isStreaming: false,
        activeTools: [],
        wheelchairMode: false,
        rainMode: false,
        itinerary: null,
        geojson: null,
        comparison: [],
        pendingDisambiguation: [],
        reservations: [],
        foliumUrl: null,
        activePresetId: null,
        hoveredPoiId: null,
        selectedPoiId: null,
        selectedPoi: null,
        activeTab: "itinerary",
      };
    });

    toast.success("Nueva sesión iniciada.");
  },

  setWheelchairMode: (value) => set({ wheelchairMode: value }),
  setRainMode: (value) => set({ rainMode: value }),
  setShowExcludedOnMap: (value) => set({ showExcludedOnMap: value }),
  setHoveredPoiId: (poiId) => set({ hoveredPoiId: poiId }),

  openPoiDrawer: async (poiId) => {
    if (!poiId || !poiId.startsWith("ATR-")) {
      toast.info("Esta parada corresponde a una pausa de almuerzo sin ficha patrimonial.");
      return;
    }
    const cached = get().catalog.find((p) => p.id === poiId) ?? null;
    set({
      selectedPoiId: poiId,
      selectedPoi: cached,
      isLoadingPoi: cached === null,
    });

    try {
      const fresh = await fetchPoiById(poiId);
      if (get().selectedPoiId === poiId) {
        set({ selectedPoi: fresh, isLoadingPoi: false });
      }
    } catch (err) {
      if (get().selectedPoiId === poiId) {
        set({ isLoadingPoi: false });
        if (!cached) {
          const msg = err instanceof Error ? err.message : "No se pudo cargar la ficha.";
          toast.error(msg);
        }
      }
    }
  },

  closePoiDrawer: () => set({ selectedPoiId: null, selectedPoi: null, isLoadingPoi: false }),
  setActiveTab: (tab) => set({ activeTab: tab }),
  setMobilePane: (pane) => set({ mobilePane: pane }),
}));
