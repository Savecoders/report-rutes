import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import test from "node:test";

const require = createRequire(new URL("../package.json", import.meta.url));
const ts = require("typescript");
const root = fileURLToPath(new URL("../src/", import.meta.url));
const jsx = (type, props) => ({ type, props: props ?? {} });
function load(path, mocks = {}) {
  const source = readFileSync(resolve(root, path), "utf8");
  const code = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  }).outputText;
  const exports = {};
  vm.runInNewContext(code, {
    exports,
    window: { sessionStorage: { getItem: () => "test", setItem() {} } },
    console,
    URL,
    AbortController,
    DOMException,
    Error,
    require(name) {
      if (name in mocks) return mocks[name];
      if (name === "react/jsx-runtime") return { jsx, jsxs: jsx };
      if (name === "react")
        return { useMemo: (fn) => fn(), useState: (value) => [value, () => {}] };
      if (name.startsWith("@usalyt/ui/") || name === "lucide-react")
        return new Proxy({}, { get: (_, key) => key });
      if (name.startsWith("@/")) return load(name.slice(2) + ".ts", mocks);
      throw new Error(`Unexpected import: ${name}`);
    },
  });
  return exports;
}
function nodes(tree) {
  if (tree == null || typeof tree !== "object") return [];
  if (Array.isArray(tree)) return tree.flatMap(nodes);
  return [tree, ...nodes(tree.props?.children)];
}
function text(tree) {
  if (tree == null || typeof tree === "boolean") return "";
  if (typeof tree !== "object") return String(tree);
  if (Array.isArray(tree)) return tree.map(text).join("");
  return text(tree.props?.children);
}
const poi = {
  id: "ATR-1",
  name: "Plaza",
  parish: "Centro",
  aliases: [],
  poi_type: "plaza",
  price_usd: 0,
  price_source: "unlisted",
};
function panel(overrides = {}, initialFilters) {
  const calls = [];
  const state = {
    catalog: [poi],
    catalogLoading: false,
    catalogError: null,
    refreshCatalog: () => calls.push("retry"),
    openPoiDrawer: (id) => calls.push(id),
    ...overrides,
  };
  let index = 0;
  const react = {
    useMemo: (fn) => fn(),
    useState: (value) => {
      const key = index++;
      return [
        initialFilters ? initialFilters[key] : value,
        (next) => {
          if (initialFilters) initialFilters[key] = next;
        },
      ];
    },
  };
  const { CatalogPanel } = load("components/CatalogPanel.tsx", {
    react,
    "@/store/useSessionStore": { useSessionStore: (selector) => selector(state) },
  });
  return { tree: CatalogPanel(), calls };
}
function store(api = {}) {
  let state;
  const mocks = {
    "@usalyt/ui/sonner": { toast: { error() {}, info() {}, success() {} } },
    "@/data/presets": { DEMO_COMPARE_PRESETS: [] },
    "@/lib/api": api,
    zustand: {
      create: (factory) => {
        const set = (patch) => {
          state = { ...state, ...(typeof patch === "function" ? patch(state) : patch) };
        };
        state = factory(set, () => state);
        return { getState: () => state, setState: set };
      },
    },
  };
  return load("store/useSessionStore.ts", mocks).useSessionStore;
}

test("catalog failure is distinct from empty and has a working retry", () => {
  const { tree, calls } = panel({ catalog: [], catalogError: "offline" });
  assert.match(text(tree), /Catálogo no disponible/);
  const retry = nodes(tree).find((n) => text(n) === "Reintentar catálogo" && n.props.onClick);
  assert.ok(retry);
  retry.props.onClick();
  assert.deepEqual(calls, ["retry"]);
  assert.doesNotMatch(text(tree), /Mostrando 0/);
});
test("loaded empty and loading are separate states", () => {
  const empty = panel({ catalog: [] }).tree;
  assert.ok(nodes(empty).some((n) => n.props.title === "Catálogo vacío"));
  const loading = panel({ catalogLoading: true }).tree;
  assert.match(text(loading), /Cargando catálogo/);
  assert.ok(nodes(loading).some((n) => n.type === "output"));
});
test("POI opens from a named native button; existing catalog and search remain", () => {
  const { tree, calls } = panel();
  const button = nodes(tree).find((n) => n.type === "button" && text(n) === poi.name);
  assert.ok(button);
  assert.equal(button.props.type, "button");
  button.props.onClick();
  assert.deepEqual(calls, [poi.id]);
  assert.match(text(tree), /Mostrando 1 de 1/);
  assert.ok(nodes(tree).some((n) => n.props["aria-label"] === "Filtrar catálogo de atractivos"));
});
test("filtered no results retains criteria and clears every filter", () => {
  const filters = ["missing", "museo_grande", true, true];
  const { tree } = panel({}, filters);
  assert.ok(nodes(tree).some((n) => n.props.title === "Sin coincidencias"));
  assert.ok(nodes(tree).some((n) => n.props.value === "missing"));
  const clear = nodes(tree).find((n) => text(n) === "Limpiar filtros" && n.props.onClick);
  assert.ok(clear);
  clear.props.onClick();
  assert.deepEqual(filters, ["", "all", false, false]);
});

test("prices respect the source, including reference zero and unpublished positive values", () => {
  const { getCatalogPriceLabel } = load("lib/catalogPresentation.ts");
  for (const [source, amount, expected] of [
    ["guide_exact", 0, "Gratis"],
    ["guide_exact", 3, "USD 3.00"],
    ["default_tier", 0, "USD 0.00 · Referencial"],
    ["default_tier", 3, "USD 3.00 · Referencial"],
    ["unlisted", 0, "Sin tarifa publicada"],
    ["unlisted", 3, "Sin tarifa publicada"],
  ]) {
    assert.equal(getCatalogPriceLabel({ price_source: source, price_usd: amount }), expected);
  }
});
test("catalog retry isolates session state, preserves records on failure, and recovers", async () => {
  let fail = true;
  const requests = [];
  const s = store({
    fetchPois: async (params) => {
      requests.push(params);
      if (fail) throw Error("offline");
      return { items: [poi] };
    },
  });
  const saved = {
    catalog: [poi],
    messages: [{ content: "draft" }],
    itinerary: { stops: [] },
    activePresetId: "demo",
    mobilePane: "chat",
    wheelchairMode: true,
  };
  s.setState(saved);
  const pending = s.getState().refreshCatalog();
  assert.equal(s.getState().catalogLoading, true);
  await pending;
  assert.equal(s.getState().catalogError, "offline");
  assert.equal(s.getState().catalogLoading, false);
  for (const [key, value] of Object.entries(saved)) assert.equal(s.getState()[key], value);
  fail = false;
  await s.getState().refreshCatalog();
  assert.equal(s.getState().catalogError, null);
  assert.equal(s.getState().catalog[0].id, poi.id);
  assert.equal(JSON.stringify(requests), '[{"in_bbox":true},{"in_bbox":true}]');
});
test("bootstrap preserves existing session hydration and records catalog errors", async () => {
  const snapshot = {
    wheelchair_mode: true,
    rain_mode: false,
    itinerary: { stops: [] },
    geojson: null,
    folium_url: null,
  };
  const s = store({
    fetchHealth: async () => ({ llm_ready: true }),
    fetchPois: async () => {
      throw Error("offline");
    },
    fetchSessionState: async () => snapshot,
    fetchReservations: async () => ({ total: 2 }),
  });
  await s.getState().bootstrap();
  assert.equal(s.getState().catalogError, "offline");
  assert.equal(s.getState().catalogLoading, false);
  assert.equal(s.getState().itinerary, snapshot.itinerary);
  assert.equal(s.getState().wheelchairMode, true);
  assert.equal(s.getState().healthStatus, "online");
  assert.equal(s.getState().reservationsCount, 2);
});
test("health retry retains session data and still reports server health", async () => {
  const health = { llm_ready: true };
  const s = store({ fetchHealth: async () => health });
  const messages = [{ content: "Keep this" }];
  s.setState({ messages, healthStatus: "offline", healthError: "offline" });
  const pending = s.getState().refreshHealth();
  assert.equal(s.getState().healthStatus, "loading");
  await pending;
  assert.equal(s.getState().health, health);
  assert.equal(s.getState().healthError, null);
  assert.equal(s.getState().healthStatus, "online");
  assert.equal(s.getState().messages, messages);
});

test("drawer offers a working retry and uses the same source-aware price as the catalog", () => {
  const calls = [];
  const state = {
    selectedPoiId: poi.id,
    selectedPoi: null,
    isLoadingPoi: false,
    openPoiDrawer: (id) => calls.push(id),
  };
  const { PoiDrawer } = load("components/PoiDrawer.tsx", {
    "@usalyt/ui/button": { Button: "Button", buttonVariants: () => "" },
    "@/store/useSessionStore": { useSessionStore: (selector) => selector(state) },
  });
  const retry = nodes(PoiDrawer()).find((n) => text(n) === "Reintentar ficha" && n.props.onClick);
  assert.ok(retry);
  retry.props.onClick();
  assert.deepEqual(calls, [poi.id]);
  state.selectedPoi = {
    ...poi,
    schedule: { by_weekday: {} },
    duration_min: 30,
    duration_source: "default_tier",
    lat: 0,
    lon: 0,
    snap_distance_m: null,
  };
  assert.match(text(PoiDrawer()), /Sin tarifa publicada/);
  assert.match(text(panel().tree), /Sin tarifa publicada/);
});

test("mobile connection recovery is outside the crowded header and no count is invented", () => {
  let retries = 0;
  const state = {
    health: null,
    healthStatus: "offline",
    catalogLoading: false,
    catalogError: "offline",
    catalog: [],
    refreshHealth() {
      retries++;
    },
  };
  const { HeaderBar } = load("components/HeaderBar.tsx", {
    "@/store/useSessionStore": { useSessionStore: (selector) => selector(state) },
  });
  const tree = HeaderBar();
  const header = nodes(tree).find((n) => n.type === "header");
  const mobile = nodes(tree).find((n) => n.props["aria-label"] === "Estado de conexión");
  assert.ok(mobile);
  assert.ok(!nodes(header).includes(mobile));
  assert.match(text(mobile), /Sin conexión/);
  nodes(mobile)
    .find((n) => n.props.onClick)
    .props.onClick();
  assert.equal(retries, 1);
  assert.doesNotMatch(text(tree), /48 atractivos/);
  state.healthStatus = "online";
  assert.match(text(HeaderBar()), /Catálogo no disponible/);
  state.catalogError = null;
  state.catalogLoading = true;
  assert.match(text(HeaderBar()), /Cargando catálogo/);
  state.catalogLoading = false;
  assert.match(text(HeaderBar()), /0 atractivos/);
});

test("older startup failure cannot hide a newer successful catalog", async () => {
  const first = Promise.withResolvers();
  const second = Promise.withResolvers();
  let calls = 0;
  const s = store({
    fetchHealth: async () => ({ llm_ready: true }),
    fetchPois: () => (++calls === 1 ? first.promise : second.promise),
    fetchSessionState: async () => ({
      wheelchair_mode: false,
      rain_mode: false,
      itinerary: null,
      geojson: null,
      folium_url: null,
    }),
    fetchReservations: async () => ({ total: 0 }),
  });

  const older = s.getState().bootstrap();
  const newer = s.getState().bootstrap();
  second.resolve({ items: [poi] });
  await newer;
  first.reject(Error("older request offline"));
  await older;
  assert.equal(s.getState().catalog.length, 1);
  assert.equal(s.getState().catalogLoading, false);
  assert.equal(s.getState().catalogError, null);
});
