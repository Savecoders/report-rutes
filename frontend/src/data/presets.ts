import type { RouteCompareRequest } from "@/types/api";

export interface QuickPromptChip {
  id: string;
  label: string;
  category: "ruta" | "normativa" | "control" | "reserva";
  prompt: string;
  wheelchair?: boolean;
  rain?: boolean;
}

export const QUICK_PROMPT_CHIPS: QuickPromptChip[] = [
  {
    id: "wed-4h",
    label: "Miércoles 4h desde Plaza Grande",
    category: "ruta",
    prompt:
      "Planifica una ruta patrimonial para el miércoles 9 de diciembre de 2026 desde Plaza Grande, iniciando a las 10:00 por 4 horas. Me interesan el arte colonial, las iglesias históricas y los museos.",
  },
  {
    id: "mon-museums",
    label: "Lunes (museos cerrados)",
    category: "ruta",
    prompt:
      "Quiero recorrer museos e iglesias el lunes 7 de diciembre de 2026 desde las 10:00 durante 3 horas partiendo de Plaza Grande.",
  },
  {
    id: "flash-rule",
    label: "¿Flash en iglesias?",
    category: "normativa",
    prompt: "¿Se permite tomar fotografías con flash dentro de las iglesias patrimoniales?",
  },
  {
    id: "best-hotel",
    label: "¿Mejor hotel? (fuera de alcance)",
    category: "control",
    prompt: "¿Cuál es el mejor hotel boutique de cinco estrellas cerca de Plaza Grande?",
  },
  {
    id: "wheelchair",
    label: "Silla de ruedas",
    category: "ruta",
    prompt:
      "Necesito una ruta accesible en silla de ruedas este miércoles desde Plaza Grande, 10:00, por 3 horas.",
    wheelchair: true,
  },
  {
    id: "san-francisco",
    label: "Ambiguo: San Francisco",
    category: "control",
    prompt: "Quiero visitar San Francisco este miércoles por la mañana, ¿qué opciones existen?",
  },
  {
    id: "reserve-incomplete",
    label: "Reservar sin personas",
    category: "reserva",
    prompt:
      "Registra mi reserva del itinerario actual a nombre de María Elena Paredes para el miércoles 9 de diciembre de 2026 a las 10:00 desde Plaza Grande.",
  },
];

export interface DemoComparePreset {
  id: string;
  label: string;
  shortLabel: string;
  description: string;
  request: Omit<RouteCompareRequest, "thread_id">;
}

export const DEMO_COMPARE_PRESETS: DemoComparePreset[] = [
  {
    id: "wednesday-classic",
    label: "Miércoles demo (4h + almuerzo)",
    shortLabel: "Miércoles demo",
    description:
      "Salida 10:00 desde Plaza Grande (240 min). Combina iglesias barrocas, museos coloniales, Santa Clara (solo misa) y pausa de almuerzo.",
    request: {
      start_poi_id: "ATR-148",
      date_iso: "2026-12-09",
      start_time: "10:00",
      budget_min: 240,
      wheelchair_mode: false,
      rain_mode: false,
      solver: "branch_and_bound",
      candidates: [
        { poi_id: "ATR-085", interest: 0.96 },
        { poi_id: "ATR-091", interest: 0.9 },
        { poi_id: "ATR-094", interest: 0.88 },
        { poi_id: "ATR-014", interest: 0.85 },
        { poi_id: "ATR-004", interest: 0.82 },
        { poi_id: "ATR-018", interest: 0.84 },
        { poi_id: "ATR-211", interest: 0.86 },
        { poi_id: "ATR-015", interest: 0.72 },
        { poi_id: "ATR-083", interest: 0.76 },
        { poi_id: "ATR-098", interest: 0.68 },
      ],
    },
  },
  {
    id: "monday-closures",
    label: "Lunes (museos cerrados)",
    shortLabel: "Lunes",
    description:
      "Verifica la exclusión automática de museos municipales cerrados los lunes y prioriza templos abiertos.",
    request: {
      start_poi_id: "ATR-148",
      date_iso: "2026-12-07",
      start_time: "10:00",
      budget_min: 210,
      wheelchair_mode: false,
      rain_mode: false,
      solver: "branch_and_bound",
      candidates: [
        { poi_id: "ATR-085", interest: 0.95 },
        { poi_id: "ATR-091", interest: 0.91 },
        { poi_id: "ATR-018", interest: 0.89 },
        { poi_id: "ATR-014", interest: 0.87 },
        { poi_id: "ATR-004", interest: 0.85 },
        { poi_id: "ATR-009", interest: 0.81 },
        { poi_id: "ATR-094", interest: 0.84 },
        { poi_id: "ATR-092", interest: 0.74 },
        { poi_id: "ATR-100", interest: 0.71 },
      ],
    },
  },
  {
    id: "wheelchair-accessible",
    label: "Silla de ruedas (sin gradas)",
    shortLabel: "Silla de ruedas",
    description:
      "Usa el grafo peatonal sin escalinatas (714 aristas steps excluidas) y descarta zonas con pendiente pronunciada.",
    request: {
      start_poi_id: "ATR-148",
      date_iso: "2026-12-09",
      start_time: "10:00",
      budget_min: 180,
      wheelchair_mode: true,
      rain_mode: false,
      solver: "branch_and_bound",
      candidates: [
        { poi_id: "ATR-091", interest: 0.93 },
        { poi_id: "ATR-004", interest: 0.9 },
        { poi_id: "ATR-085", interest: 0.89 },
        { poi_id: "ATR-150", interest: 0.78 },
        { poi_id: "ATR-151", interest: 0.72 },
        { poi_id: "ATR-051", interest: 0.86 },
        { poi_id: "ATR-008", interest: 0.82 },
        { poi_id: "ATR-031", interest: 0.8 },
      ],
    },
  },
  {
    id: "rain-indoor",
    label: "Modo lluvia (bajo techo)",
    shortLabel: "Modo lluvia",
    description:
      "Filtra atractivos al aire libre y plazas, priorizando museos, centros culturales y templos cubiertos.",
    request: {
      start_poi_id: "ATR-148",
      date_iso: "2026-12-09",
      start_time: "10:30",
      budget_min: 180,
      wheelchair_mode: false,
      rain_mode: true,
      solver: "branch_and_bound",
      candidates: [
        { poi_id: "ATR-085", interest: 0.94 },
        { poi_id: "ATR-004", interest: 0.88 },
        { poi_id: "ATR-014", interest: 0.86 },
        { poi_id: "ATR-024", interest: 0.79 },
        { poi_id: "ATR-015", interest: 0.77 },
        { poi_id: "ATR-150", interest: 0.82 },
        { poi_id: "ATR-151", interest: 0.76 },
        { poi_id: "ATR-008", interest: 0.91 },
      ],
    },
  },
  {
    id: "with-panecillo",
    label: "Con El Panecillo (taxi separado)",
    shortLabel: "Con El Panecillo",
    description:
      "Incluye el Monumento Virgen de El Panecillo con tramo en taxi desde Plaza de Santo Domingo (USD 3.00 por trayecto).",
    request: {
      start_poi_id: "ATR-148",
      date_iso: "2026-12-09",
      start_time: "09:30",
      budget_min: 270,
      wheelchair_mode: false,
      rain_mode: false,
      must_include_ids: ["ATR-008"],
      solver: "branch_and_bound",
      candidates: [
        { poi_id: "ATR-008", interest: 0.98, mandatory: true },
        { poi_id: "ATR-085", interest: 0.94 },
        { poi_id: "ATR-099", interest: 0.82 },
        { poi_id: "ATR-091", interest: 0.88 },
        { poi_id: "ATR-018", interest: 0.84 },
        { poi_id: "ATR-094", interest: 0.85 },
        { poi_id: "ATR-011", interest: 0.73 },
      ],
    },
  },
];
