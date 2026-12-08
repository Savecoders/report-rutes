export type PoiType =
  | "iglesia_convento"
  | "museo_pequeno"
  | "museo_grande"
  | "plaza"
  | "mercado"
  | "basilica"
  | "monumento"
  | "centro_cultural"
  | "teatro"
  | "otro";

export type ScheduleMode =
  | "fixed"
  | "always_open"
  | "by_event"
  | "december_reservation"
  | "mass_only"
  | "parish_office"
  | "missing";

export type ExclusionReasonCode =
  | "below_interest_threshold"
  | "user_excluded_category"
  | "outside_graph_bbox"
  | "closed_at_arrival"
  | "past_last_entry"
  | "mass_only"
  | "reservation_required"
  | "by_event_only"
  | "wheelchair_restricted"
  | "rain_outdoor_filtered"
  | "max_large_museums"
  | "time_budget_exceeded"
  | "lower_priority_trimmed"
  | "duplicate_record"
  | "unknown_place";

export type SolverName = "greedy" | "branch_and_bound" | "ortools";

export interface TimeInterval {
  open_min: number;
  close_min: number;
  last_entry_min: number | null;
}

export interface ScheduleSpec {
  mode: ScheduleMode;
  by_weekday: Record<string, TimeInterval[]>;
  reservation_weekdays: number[];
  raw_text: string;
  parse_source: "deterministic" | "llm_few_shot" | "manual_verified";
  notes: string | null;
}

export interface PoiRecord {
  id: string;
  name: string;
  category_raw: string;
  poi_type: PoiType;
  parish: string;
  description: string;
  description_truncated: boolean;
  address: string | null;
  schedule: ScheduleSpec;
  pets_allowed: boolean | null;
  lat: number;
  lon: number;
  in_graph_bbox: boolean;
  in_historic_center: boolean;
  nearest_node_id: number | null;
  snap_distance_m: number | null;
  wheelchair_node_id: number | null;
  wheelchair_reachable: boolean;
  duration_min: number;
  duration_source: "guide_exact" | "default_tier";
  is_large_museum: boolean;
  is_lunch_spot: boolean;
  price_usd: number;
  price_source: "guide_exact" | "default_tier" | "unlisted";
  price_note: string | null;
  indoor: boolean;
  slope_zone: boolean;
  wheelchair_recommended: boolean;
  duplicate_of: string | null;
  aliases: string[];
}

export interface ExcludedCandidate {
  poi_id: string;
  name: string;
  interest: number;
  reason_code: ExclusionReasonCode;
  reason_text: string;
}

export interface ScheduledStop {
  order: number;
  poi_id: string;
  name: string;
  poi_type: string;
  lat: number;
  lon: number;
  arrival_time: string;
  departure_time: string;
  arrival_min: number;
  departure_min: number;
  travel_mode: "walk" | "taxi";
  travel_min: number;
  travel_distance_m: number;
  visit_min: number;
  interest: number;
  entry_cost_usd: number;
  transport_cost_usd: number;
  is_lunch: boolean;
  is_large_museum: boolean;
  notes: string[];
}

export interface RouteSegment {
  from_name: string;
  to_name: string;
  travel_mode: "walk" | "taxi";
  distance_m: number;
  travel_min: number;
  /** Backend provides [lat, lon] pairs */
  coords: [number, number][];
}

export interface ItineraryResult {
  solver: SolverName;
  solve_time_ms: number;
  states_evaluated: number;
  date_iso: string;
  weekday: number;
  weekday_name: string;
  start_id: string | null;
  start_name: string;
  start_lat: number;
  start_lon: number;
  start_time: string;
  end_time: string;
  budget_min: number;
  used_min: number;
  total_walk_distance_m: number;
  total_interest: number;
  entry_cost_usd_per_person: number;
  transport_cost_usd: number;
  lunch_scheduled: boolean;
  wheelchair_mode: boolean;
  rain_mode: boolean;
  stops: ScheduledStop[];
  excluded: ExcludedCandidate[];
  segments: RouteSegment[];
  route_coords: [number, number][];
  replaced_stops: string[];
  warnings: string[];
}

export interface SolverSummary {
  solver: SolverName;
  label: string;
  total_interest: number;
  stop_count: number;
  stop_ids: string[];
  stop_names: string[];
  used_min: number;
  entry_cost_usd_per_person: number;
  transport_cost_usd: number;
  solve_time_ms: number;
  states_evaluated: number;
  optimality_gap_pct: number;
}

export interface HealthResponse {
  status: string;
  catalog_total: number;
  catalog_in_bbox: number;
  catalog_historic_center: number;
  graph_loaded: boolean;
  graph_stats: Record<string, number>;
  chroma_ready: boolean;
  llm_ready: boolean;
  chat_model: string;
  embedding_model: string;
  checkpointer_backend: string;
  phoenix_enabled: boolean;
}

export interface PoiListResponse {
  total: number;
  items: PoiRecord[];
}

export interface CandidateInput {
  poi_id: string;
  interest: number;
  mandatory?: boolean;
}

export interface RouteCompareRequest {
  thread_id?: string | null;
  start_poi_id?: string | null;
  start_name?: string | null;
  start_lat?: number | null;
  start_lon?: number | null;
  candidates: CandidateInput[];
  start_time?: string;
  budget_min?: number;
  date_iso?: string;
  excluded_types?: string[];
  must_include_ids?: string[];
  wheelchair_mode?: boolean;
  rain_mode?: boolean;
  include_lunch?: boolean | null;
  solver?: SolverName;
}

export interface GeoJsonStartProps {
  kind: "start";
  name: string;
  poi_id: string | null;
  time: string;
}

export interface GeoJsonSegmentProps {
  kind: "segment";
  segment_index: number;
  from_name: string;
  to_name: string;
  travel_mode: "walk" | "taxi";
  distance_m: number;
  travel_min: number;
}

export interface GeoJsonStopProps {
  kind: "stop" | "lunch";
  order: number;
  poi_id: string;
  name: string;
  poi_type: string;
  arrival_time: string;
  departure_time: string;
  visit_min: number;
  travel_mode: "walk" | "taxi";
  travel_min: number;
  interest: number;
  entry_cost_usd: number;
  transport_cost_usd: number;
  is_lunch: boolean;
}

export interface GeoJsonExcludedProps {
  kind: "excluded";
  poi_id: string;
  name: string;
  interest: number;
  reason_code: ExclusionReasonCode;
  reason_text: string;
}

export interface GeoJsonFeature {
  type: "Feature";
  geometry:
    | { type: "Point"; coordinates: [number, number] }
    | { type: "LineString"; coordinates: [number, number][] };
  properties: GeoJsonStartProps | GeoJsonSegmentProps | GeoJsonStopProps | GeoJsonExcludedProps;
}

export interface ItineraryGeoJson {
  type: "FeatureCollection";
  features: GeoJsonFeature[];
}

export interface RouteCompareResponse {
  itinerary: ItineraryResult;
  geojson: ItineraryGeoJson;
  comparison: SolverSummary[];
  folium_url: string | null;
}

export interface DisambiguationOption {
  id: string;
  nombre: string;
  poi_type: string;
  direccion: string | null;
  horario: string;
  similitud: number;
}

export interface SessionStateSnapshot {
  thread_id: string;
  wheelchair_mode: boolean;
  rain_mode: boolean;
  itinerary: ItineraryResult | null;
  geojson: ItineraryGeoJson | null;
  comparison: SolverSummary[];
  pending_disambiguation: DisambiguationOption[];
  reservations: Record<string, string | number>[];
  folium_url: string | null;
}

export interface ReservationListResponse {
  total: number;
  items: Record<string, string>[];
}

export interface ActiveToolStatus {
  tool: string;
  label: string;
  status: "running" | "done" | "error";
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: string;
  imagePreviewUrl?: string;
  imageName?: string;
  toolsUsed?: ActiveToolStatus[];
  errorCode?: string;
  guardrail?: string;
  isStreaming?: boolean;
}

export type SseEvent =
  | { event: "tool_start"; data: { tool: string; label: string } }
  | { event: "tool_end"; data: { tool: string; ok: boolean } }
  | { event: "token"; data: { content: string } }
  | { event: "state"; data: SessionStateSnapshot }
  | { event: "error"; data: { code: string; message: string } }
  | { event: "done"; data: { thread_id: string; guardrail?: string } };
