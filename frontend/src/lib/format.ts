import type { ExclusionReasonCode, PoiType, ScheduleMode } from "@/types/api";

export const POI_TYPE_LABELS: Record<PoiType, string> = {
  iglesia_convento: "Iglesia o convento",
  museo_pequeno: "Museo pequeño",
  museo_grande: "Museo grande",
  plaza: "Plaza",
  mercado: "Mercado",
  basilica: "Basílica",
  monumento: "Monumento",
  centro_cultural: "Centro cultural",
  teatro: "Teatro",
  otro: "Otro atractivo",
};

export const SCHEDULE_MODE_LABELS: Record<ScheduleMode, string> = {
  fixed: "Horario fijo semanal",
  always_open: "Abierto permanentemente",
  by_event: "Según programación / evento",
  december_reservation: "Reserva previa en diciembre",
  mass_only: "Solo en horario de misa",
  parish_office: "Horario de despacho parroquial",
  missing: "Sin horario registrado",
};

export const EXCLUSION_REASON_META: Record<
  ExclusionReasonCode,
  {
    label: string;
    tone: "neutral" | "amber" | "red" | "cobalt" | "teal";
  }
> = {
  below_interest_threshold: { label: "Afinidad baja", tone: "neutral" },
  user_excluded_category: { label: "Categoría excluida", tone: "neutral" },
  outside_graph_bbox: { label: "Fuera de cobertura", tone: "red" },
  closed_at_arrival: { label: "Cerrado al llegar", tone: "red" },
  past_last_entry: { label: "Pasado último ingreso", tone: "amber" },
  mass_only: { label: "Solo horario de misa", tone: "amber" },
  reservation_required: { label: "Requiere reserva", tone: "amber" },
  by_event_only: { label: "Solo por evento", tone: "amber" },
  wheelchair_restricted: { label: "No accesible en silla", tone: "cobalt" },
  rain_outdoor_filtered: { label: "Exterior (modo lluvia)", tone: "teal" },
  max_large_museums: { label: "Límite museos grandes", tone: "amber" },
  time_budget_exceeded: { label: "Sin tiempo disponible", tone: "neutral" },
  lower_priority_trimmed: { label: "Menor prioridad OPTW", tone: "neutral" },
  duplicate_record: { label: "Registro duplicado", tone: "neutral" },
  unknown_place: { label: "Lugar no identificado", tone: "red" },
};

export const WEEKDAY_NAMES: Record<number, string> = {
  0: "Lunes",
  1: "Martes",
  2: "Miércoles",
  3: "Jueves",
  4: "Viernes",
  5: "Sábado",
  6: "Domingo",
};

export function getPoiTypeLabel(poiType: string): string {
  return POI_TYPE_LABELS[poiType as PoiType] ?? poiType.replace(/_/g, " ");
}

export function formatUsd(amount: number): string {
  return `USD ${amount.toFixed(2)}`;
}

export function formatKm(meters: number): string {
  if (meters < 1000) {
    return `${Math.round(meters)} m`;
  }
  return `${(meters / 1000).toFixed(2)} km`;
}

export function formatMinutes(min: number): string {
  const rounded = Math.round(min);
  if (rounded < 60) {
    return `${rounded} min`;
  }
  const h = Math.floor(rounded / 60);
  const m = rounded % 60;
  return m === 0 ? `${h} h` : `${h} h ${m} min`;
}

export function formatMinOfDay(minOfDay: number): string {
  const clamped = Math.max(0, Math.min(1440, Math.round(minOfDay)));
  const hh = Math.floor(clamped / 60)
    .toString()
    .padStart(2, "0");
  const mm = (clamped % 60).toString().padStart(2, "0");
  return `${hh}:${mm}`;
}

export function formatClockNow(): string {
  return new Date().toLocaleTimeString("es-EC", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

export function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function generateThreadId(): string {
  const randomPart =
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID().slice(0, 8)
      : Math.random().toString(36).slice(2, 10);
  return `rp_${randomPart}`;
}

export function googleMapsUrl(lat: number, lon: number): string {
  return `https://www.google.com/maps?q=${lat.toFixed(6)},${lon.toFixed(6)}`;
}
