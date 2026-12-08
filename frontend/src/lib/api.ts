import type {
  HealthResponse,
  PoiListResponse,
  PoiRecord,
  ReservationListResponse,
  RouteCompareRequest,
  RouteCompareResponse,
  SessionStateSnapshot,
  SseEvent,
} from "@/types/api";

const API_BASE = "/api";

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown; message?: string };
    if (typeof body.detail === "string") {
      return body.detail;
    }
    if (typeof body.message === "string") {
      return body.message;
    }
  } catch {
    // Ignore non-JSON body
  }
  return `Error HTTP ${response.status} al comunicarse con el servidor.`;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/health`);
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }
  return (await res.json()) as HealthResponse;
}

export async function fetchPois(params?: {
  in_bbox?: boolean;
  historic_center?: boolean;
  poi_type?: string;
  q?: string;
}): Promise<PoiListResponse> {
  const qs = new URLSearchParams();
  if (params?.in_bbox !== undefined) qs.set("in_bbox", String(params.in_bbox));
  if (params?.historic_center !== undefined) {
    qs.set("historic_center", String(params.historic_center));
  }
  if (params?.poi_type) qs.set("poi_type", params.poi_type);
  if (params?.q) qs.set("q", params.q);
  const query = qs.toString();
  const res = await fetch(`${API_BASE}/pois${query ? `?${query}` : ""}`);
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }
  return (await res.json()) as PoiListResponse;
}

export async function fetchPoiById(poiId: string): Promise<PoiRecord> {
  const res = await fetch(`${API_BASE}/pois/${encodeURIComponent(poiId)}`);
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }
  return (await res.json()) as PoiRecord;
}

export async function fetchSessionState(threadId: string): Promise<SessionStateSnapshot> {
  const res = await fetch(`${API_BASE}/sessions/${encodeURIComponent(threadId)}/state`);
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }
  return (await res.json()) as SessionStateSnapshot;
}

export async function deleteSession(threadId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/sessions/${encodeURIComponent(threadId)}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }
}

export async function postCompareRoutes(
  payload: RouteCompareRequest
): Promise<RouteCompareResponse> {
  const res = await fetch(`${API_BASE}/routes/compare`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }
  return (await res.json()) as RouteCompareResponse;
}

export async function fetchReservations(): Promise<ReservationListResponse> {
  const res = await fetch(`${API_BASE}/reservations`);
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }
  return (await res.json()) as ReservationListResponse;
}

export function buildFoliumUrl(threadId: string, download = false): string {
  const base = `${API_BASE}/sessions/${encodeURIComponent(threadId)}/map/folium`;
  return download ? `${base}?download=true` : base;
}

export interface StreamChatOptions {
  threadId: string;
  message: string;
  imageFile?: File | null;
  wheelchair?: boolean;
  rain?: boolean;
  signal?: AbortSignal;
  onEvent: (event: SseEvent) => void;
}

function parseSseFrame(rawBlock: string): SseEvent | null {
  const lines = rawBlock.split(/\r?\n/);
  let eventName = "message";
  const dataLines: string[] = [];

  for (const line of lines) {
    if (line.startsWith(":")) continue;
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trimStart());
    }
  }

  if (dataLines.length === 0) {
    return null;
  }

  const rawData = dataLines.join("\n");
  try {
    const parsed = JSON.parse(rawData) as unknown;
    switch (eventName) {
      case "tool_start":
      case "tool_end":
      case "token":
      case "state":
      case "error":
      case "done":
        return { event: eventName, data: parsed } as SseEvent;
      default:
        return null;
    }
  } catch {
    return null;
  }
}

export async function streamChatTurn(options: StreamChatOptions): Promise<void> {
  const { threadId, message, imageFile, wheelchair, rain, signal, onEvent } = options;

  let res: Response;
  if (imageFile) {
    const form = new FormData();
    form.append("thread_id", threadId);
    form.append("message", message);
    form.append("image", imageFile);
    if (wheelchair !== undefined) form.append("wheelchair", String(wheelchair));
    if (rain !== undefined) form.append("rain", String(rain));
    res = await fetch(`${API_BASE}/chat/stream`, {
      method: "POST",
      body: form,
      signal,
    });
  } else {
    res = await fetch(`${API_BASE}/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        thread_id: threadId,
        message,
        wheelchair,
        rain,
      }),
      signal,
    });
  }

  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }
  if (!res.body) {
    throw new Error("El servidor no devolvió un flujo de eventos SSE.");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const parts = buffer.split(/\r?\n\r?\n/);
      buffer = parts.pop() ?? "";

      for (const block of parts) {
        const trimmed = block.trim();
        if (!trimmed) continue;
        const parsed = parseSseFrame(trimmed);
        if (parsed) {
          onEvent(parsed);
        }
      }
    }

    buffer += decoder.decode();
    const trailing = buffer.trim();
    if (trailing) {
      const parsed = parseSseFrame(trailing);
      if (parsed) {
        onEvent(parsed);
      }
    }
  } finally {
    reader.releaseLock();
  }
}
