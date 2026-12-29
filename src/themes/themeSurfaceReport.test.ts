// @vitest-environment happy-dom
import { afterEach, describe, expect, it, vi } from "vitest";

import { themeLayoutSignals, themeSurfaceReport, watchThemeLayout } from "./themeSurfaceReport";
import steamWebStates from "./fixtures/steam-web-states.json";

function box(left: number, width: number, height: number) {
  return { left, right: left + width, top: 0, bottom: height, width, height, x: left, y: 0, toJSON() {} } as DOMRect;
}

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  document.body.innerHTML = "";
  document.documentElement.removeAttribute("data-cromo-stage");
  document.documentElement.removeAttribute("data-cromo-native");
});

describe("themeSurfaceReport", () => {
  it("distinguishes Cromo 0.3.0 covering Manage from Steam taking over, once per visit", () => {
    vi.useFakeTimers();
    vi.stubGlobal("requestIdleCallback", (fn: () => void) => setTimeout(fn, 0));
    vi.stubGlobal("cancelIdleCallback", clearTimeout);
    const location = { pathname: "/settings/home" };
    const listen = vi.fn((_callback: (where: typeof location) => void) => vi.fn());
    vi.stubGlobal("SteamUIStore", { WindowStore: { GamepadUIMainWindowInstance: { m_history: { location, listen } } } });
    document.body.innerHTML = `<main class="cromo" data-view="library" data-webgl="true">Private title</main>`;
    const root = document.documentElement;
    root.setAttribute("data-cromo-stage", "");
    const emit = vi.fn();
    const watcher = watchThemeLayout(() => document, emit);
    const navigate = (pathname: string) => {
      location.pathname = pathname;
      listen.mock.calls[0]![0](location);
      vi.runAllTimers();
    };
    try {
      watcher.schedule();
      vi.runAllTimers();
      navigate("/library/collection/private");
      expect(emit).not.toHaveBeenCalled();
      navigate("/library/collection/hidden");
      expect(themeSurfaceReport(window).navigation).toMatchObject({ route: "hidden_collection" });
      watcher.schedule();
      vi.runAllTimers();
      navigate("/settings/home");
      root.removeAttribute("data-cromo-stage");
      root.setAttribute("data-cromo-native", "");
      document.querySelector("main")!.hidden = true;
      navigate("/library/collection/hidden");
      expect(emit.mock.calls.map(([code]) => code)).toEqual(["theme_native_page_covered", "theme_native_page_released"]);
      expect(JSON.stringify(emit.mock.calls)).not.toMatch(/private|hidden|collection/i);
    } finally {
      watcher.stop();
    }
  });

  it("measures Loop inside its shadow root separately from the native carousel", () => {
    document.body.innerHTML = `<div data-pdc-loop-home style="visibility:visible"></div>`;
    const loop = document.body.firstElementChild!;
    const shadow = loop.attachShadow({ mode: "open" });
    shadow.innerHTML = `<div class="stage" data-gl data-ready><canvas data-pdc-loop-canvas width="1386" height="866"></canvas></div>`;
    vi.spyOn(loop, "getBoundingClientRect").mockReturnValue(box(0, window.innerWidth / 2, window.innerHeight));
    const surface = themeSurfaceReport(window);
    expect(themeLayoutSignals(surface)).toEqual(["theme_viewport_gap"]);
    expect(surface).toMatchObject({ loop_ready: true, loop_webgl: true, loop_flat: false, loop_canvas_w: 1386, loop_canvas_h: 866 });
    shadow.innerHTML = `<div class="stage" data-flat data-ready></div>`;
    expect(themeSurfaceReport(window)).toMatchObject({ loop_webgl: false, loop_flat: true });
  });

  it("only reports a recovery after seeing the stage cover the screen again", () => {
    vi.useFakeTimers();
    vi.stubGlobal("requestIdleCallback", (fn: () => void) => setTimeout(fn, 0));
    vi.stubGlobal("cancelIdleCallback", clearTimeout);
    document.body.innerHTML = `<div data-pdc-hyb-home style="visibility:visible"></div>`;
    const stage = document.body.firstElementChild!;
    const rect = vi.spyOn(stage, "getBoundingClientRect").mockReturnValue(box(0, 400, 300));
    const emit = vi.fn();
    const watcher = watchThemeLayout(() => document, emit);
    try {
      watcher.schedule();
      vi.runAllTimers();
      window.dispatchEvent(new Event("resize"));
      vi.runAllTimers();
      stage.remove();
      watcher.schedule();
      vi.runAllTimers();
      expect(emit.mock.calls.map(([code]) => code)).toEqual(["theme_viewport_gap"]);
      document.body.append(stage);
      rect.mockReturnValue(box(0, window.innerWidth, window.innerHeight));
      watcher.schedule();
      vi.runAllTimers();
      expect(emit.mock.calls.map(([code]) => code)).toEqual(["theme_viewport_gap", "theme_layout_recovered"]);
    } finally {
      watcher.stop();
    }
  });

  it("distinguishes an oversized Steam host from a visible theme that misses the viewport", () => {
    const surface = { vw: 1423, vh: 889, home_host_w: 18641350 };
    expect(themeLayoutSignals(surface)).toEqual(["home_host_oversized"]);
    document.body.innerHTML = `<div data-pdc-hyb-home style="visibility:visible"></div>`;
    const stage = document.body.firstElementChild!;
    const rect = vi.spyOn(stage, "getBoundingClientRect").mockReturnValue(box(40, window.innerWidth, window.innerHeight));
    expect(themeLayoutSignals(themeSurfaceReport(window))).toEqual(["theme_viewport_gap"]);
    rect.mockReturnValue(box(0, window.innerWidth, window.innerHeight));
    expect(themeLayoutSignals(themeSurfaceReport(window))).toEqual([]);
    stage.setAttribute("inert", "");
    expect(themeSurfaceReport(window)).not.toHaveProperty("stage_w");
  });
  it("distinguishes Cromo's stage from Steam's native canvases", () => {
    document.body.innerHTML = `<div id="Main"></div><main class="cromo" data-webgl="true" data-gpu-retries="1" style="visibility:visible"><canvas></canvas></main>`;
    vi.spyOn(document.querySelector("main")!, "getBoundingClientRect").mockReturnValue(box(0, 902, 508));
    expect(themeSurfaceReport(window)).toMatchObject({
      main_canvases: 0, cromo_mounted: true, cromo_webgl: true, cromo_visible: true, cromo_gpu_retries: 1,
    });
  });

  it("reports how the first cover sits against the second and where See more lands", () => {
    document.body.innerHTML = `<div id="Main"><div role="list" class="ReactVirtualized__Grid__innerScrollContainer">
      <div role="listitem" data-id="10"><div role="link" data-box="0,430,200"></div></div>
      <div role="listitem" data-id="20"><div role="link" data-box="420,150,225"></div></div>
      <div role="listitem" data-id="GoToLibrary" class="gpfocuswithin"><div role="link" data-box="300,190,92"></div></div>
    </div><canvas data-box="0,600,120"></canvas></div>`;
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
      const value = this.getAttribute("data-box");
      if (!value) return box(0, 0, 0);
      const [left, width, height] = value.split(",").map(Number);
      return box(left, width, height);
    });
    Object.defineProperty(window, "innerWidth", { configurable: true, value: 1038 });
    Object.defineProperty(window, "innerHeight", { configurable: true, value: 584 });

    expect(themeSurfaceReport(window)).toEqual({
      vw: 1038, vh: 584, home_items: 3, cromo_mounted: false,
      first_w: 430, first_h: 200, first_wide: true, first_overlap: 10,
      more_center: -124,
      main_canvases: 1, main_canvas_h: 120,
    });
  });

  it("reports a Home host wider than the window (Steam's «Fondo ampliado», Loop 0.1.1 reports)", () => {
    document.body.innerHTML = `<div id="Main"><div data-box="0,22369620,584"><div class="ReactVirtualized__Grid" data-box="0,22369620,300"><div role="list" class="ReactVirtualized__Grid__innerScrollContainer" data-box="0,3391,300">
      <div role="listitem" data-id="10"><div role="link" data-box="0,430,200"></div></div>
    </div></div></div></div>`;
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
      const value = this.getAttribute("data-box");
      if (!value) return box(0, 0, 0);
      const [left, width, height] = value.split(",").map(Number);
      return box(left, width, height);
    });
    Object.defineProperty(window, "innerWidth", { configurable: true, value: 854 });
    Object.defineProperty(window, "innerHeight", { configurable: true, value: 534 });

    expect(themeSurfaceReport(window).home_host_w).toBe(22369620);
  });

  it("ignores the carousel list itself, which is always wider than the screen", () => {
    document.body.innerHTML = `<div id="Main"><div data-box="0,854,584"><div class="ReactVirtualized__Grid" data-box="0,854,300"><div role="list" class="ReactVirtualized__Grid__innerScrollContainer" data-box="0,3391,300">
      <div role="listitem" data-id="10"><div role="link" data-box="0,430,200"></div></div>
    </div></div></div></div>`;
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
      const value = this.getAttribute("data-box");
      if (!value) return box(0, 0, 0);
      const [left, width, height] = value.split(",").map(Number);
      return box(left, width, height);
    });
    Object.defineProperty(window, "innerWidth", { configurable: true, value: 854 });
    Object.defineProperty(window, "innerHeight", { configurable: true, value: 534 });

    expect(themeSurfaceReport(window)).not.toHaveProperty("home_host_w");
  });

  it("returns nothing without Big Picture", () => {
    expect(themeSurfaceReport(null)).toEqual({});
  });
});

function navigationSource(state: typeof steamWebStates[number]["state"]) {
  return { WindowStore: { GamepadUIMainWindowInstance: {
    m_history: { location: { pathname: state.route, state: state.routeState } },
    ...(state.browserExists ? { m_StoreBrowser: {
      m_URLRequested: state.requested, m_URL: state.url, m_bLoading: state.loading, History: state.history,
    } } : {}),
  } } };
}

it.each(steamWebStates)("captures the native store loading state without copying its URLs: %#", ({ state, want }) => {
  vi.stubGlobal("SteamUIStore", navigationSource(state));
  expect(themeSurfaceReport(window).navigation).toEqual(want);
});

it("keeps private paths, tokens, titles and errors out of the navigation snapshot", () => {
  const source = navigationSource(steamWebStates[2]!.state);
  const instance = source.WindowStore.GamepadUIMainWindowInstance;
  instance.m_history.location.pathname = "/chat/private-account";
  instance.m_history.location.state = { url: "https://steamcommunity.com/id/private-account/?token=private-secret", initialIndex: -1, finalIndex: 1.5 };
  const browser = Object.assign(instance.m_StoreBrowser!, {
    m_URLRequested: "https://store.steampowered.com.evil.test/private-secret",
    m_URL: "data:text/html,private-secret",
    m_loadErrorDesc: "private-secret", LoadErrorCode: -105,
    GetBrowser: () => ({}),
    History: { index: 1, entries: [{ url: "https://example.test/private-secret", title: "private-secret" }] },
  });
  instance.m_StoreBrowser = browser;
  vi.stubGlobal("SteamUIStore", source);
  const report = themeSurfaceReport(window);
  expect(report.navigation).toEqual({ route: "other", expected: "community", requested: "http", loaded: "other", browser: "ready", loading: false, history: { index: 1, entries: 1, initial: null, final: null }, error: -105 });
  expect(JSON.stringify(report)).not.toContain("private");
});

it("keeps geometry available when Steam's navigation source throws", () => {
  vi.stubGlobal("SteamUIStore", { get WindowStore(): never { throw new Error("unavailable"); } });
  expect(themeSurfaceReport(window)).toMatchObject({ home_items: 0, main_canvases: 0 });
  expect(themeSurfaceReport(window)).not.toHaveProperty("navigation");
});

it.each([
  { path: "/store", url: "https://store.steampowered.com/", route: "store", expected: "store" },
  { path: "/externalweb", url: "about:blank", route: "externalweb", expected: "blank" },
])("identifies native web routes without retaining the destination: $path", ({ path, url, route, expected }) => {
  const source = navigationSource(steamWebStates[0]!.state);
  source.WindowStore.GamepadUIMainWindowInstance.m_history.location = { pathname: path, state: { url } };
  vi.stubGlobal("SteamUIStore", source);
  expect(themeSurfaceReport(window).navigation).toMatchObject({ route, expected });
});
