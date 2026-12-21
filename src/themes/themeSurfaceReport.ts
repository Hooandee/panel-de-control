// Report-time geometry and native web navigation, without titles, app ids, paths or URL contents.
export const STEAM_HOME_ITEMS = '#Main [role="list"].ReactVirtualized__Grid__innerScrollContainer > [role="listitem"][data-id]';
const LIBRARY_ITEM = "GoToLibrary";
const HIDDEN_COLLECTION = "/library/collection/hidden";

type UrlKind = "blank" | "store" | "community" | "http" | "other";
interface NavigationReport {
  route: "home" | "hidden_collection" | "steamweb" | "externalweb" | "store" | "other" | null;
  expected: UrlKind | null;
  requested: UrlKind | null;
  loaded: UrlKind | null;
  browser: "missing" | "unready" | "ready" | "unknown";
  loading: boolean | null;
  history: { index: number | null; entries: number | null; initial: number | null; final: number | null };
  error: number | null;
}
interface NavigationGlobals {
  SteamUIStore?: { WindowStore?: { GamepadUIMainWindowInstance?: {
    m_history?: {
      location?: { pathname?: unknown; state?: { url?: unknown; initialIndex?: unknown; finalIndex?: unknown } };
      listen?: (callback: (location: { pathname?: string }) => void) => () => void;
    };
    m_StoreBrowser?: {
      GetBrowser?: () => unknown;
      m_URLRequested?: unknown;
      m_URL?: unknown;
      m_bLoading?: unknown;
      History?: { index?: unknown; entries?: unknown };
      LoadErrorCode?: unknown;
    };
  } } };
}
type SurfaceReport = Record<string, number | boolean | null | NavigationReport>;

function reportInteger(value: unknown, minimum = 0): number | null {
  return typeof value === "number" && Number.isInteger(value) && value >= minimum && value <= 2147483647 ? value : null;
}

function urlKind(value: unknown): UrlKind | null {
  if (typeof value !== "string") return null;
  const normalized = value.trim().toLowerCase();
  if (["", "about:blank", "data:text/html,%3cbody%3e%3c%2fbody%3e", "data:text/html,<body></body>"].includes(normalized)) return "blank";
  try {
    const url = new URL(value);
    if (url.protocol !== "http:" && url.protocol !== "https:") return "other";
    if (url.hostname === "store.steampowered.com") return "store";
    if (url.hostname === "steamcommunity.com") return "community";
    return "http";
  } catch { return "other"; }
}

function navigationReport(): NavigationReport | null {
  try {
    const instance = (globalThis as NavigationGlobals).SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance;
    if (!instance) return null;
    const location = instance.m_history?.location;
    const path = location?.pathname;
    const route = typeof path !== "string" ? null : path === "/library/home" ? "home"
      : path === HIDDEN_COLLECTION ? "hidden_collection"
      : /^\/steamweb(?:\/|$)/.test(path) ? "steamweb" : /^\/externalweb(?:\/|$)/.test(path) ? "externalweb"
        : path === "/store" ? "store" : "other";
    const browser = instance.m_StoreBrowser;
    const history = browser?.History;
    return {
      route,
      expected: urlKind(location?.state?.url),
      requested: urlKind(browser?.m_URLRequested),
      loaded: urlKind(browser?.m_URL),
      browser: !browser ? "missing" : typeof browser.GetBrowser !== "function" ? "unknown" : browser.GetBrowser() ? "ready" : "unready",
      loading: typeof browser?.m_bLoading === "boolean" ? browser.m_bLoading : null,
      history: {
        index: reportInteger(history?.index),
        entries: Array.isArray(history?.entries) ? history.entries.length : null,
        initial: reportInteger(location?.state?.initialIndex),
        final: reportInteger(location?.state?.finalIndex),
      },
      error: reportInteger(browser?.LoadErrorCode, -2147483648),
    };
  } catch { return null; }
}

function rectOf(element: Element | null | undefined): DOMRect | null {
  if (!element) return null;
  const rect = element.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0 ? rect : null;
}

function linkOf(item: Element | undefined): DOMRect | null {
  return rectOf(item?.querySelector('[role="link"]'));
}

export function themeLayoutSignals(surface: SurfaceReport): string[] {
  const { vw, vh, home_host_w, stage_x, stage_y, stage_w, stage_h } = surface;
  const signals: string[] = [];
  if (typeof vw !== "number" || typeof vh !== "number" || vw <= 0 || vh <= 0) return signals;
  if (typeof home_host_w === "number" && home_host_w > vw * 4) signals.push("home_host_oversized");
  if (typeof stage_x === "number" && typeof stage_y === "number"
    && typeof stage_w === "number" && typeof stage_h === "number"
    && Math.max(stage_x, stage_y, vw - stage_x - stage_w, vh - stage_y - stage_h) > 4) {
    signals.push("theme_viewport_gap");
  }
  return signals;
}

export function themeLayout(view: Window): SurfaceReport {
  const doc = view.document;
  const report: SurfaceReport = { vw: Math.round(view.innerWidth), vh: Math.round(view.innerHeight) };
  const stage = doc.querySelector('[data-pdc-hyb-home]:not([inert], [data-pdc-hyb-motion-exit]), main.cromo[data-view="home"]:not([data-surface]), [data-pdc-loop-home]');
  const rect = rectOf(stage);
  if (rect && stage && !stage.closest('[inert], [aria-hidden="true"]')) {
    const style = view.getComputedStyle(stage);
    if (style.visibility === "visible" && style.opacity !== "0") {
      report.stage_x = Math.round(rect.left);
      report.stage_y = Math.round(rect.top);
      report.stage_w = Math.round(rect.width);
      report.stage_h = Math.round(rect.height);
    }
  }
  // Steam's expanded Home can be millions of pixels wide. Exclude the scrollable list itself.
  const main = doc.getElementById("Main");
  let node = main?.querySelector(STEAM_HOME_ITEMS)?.parentElement?.parentElement;
  let widest = 0;
  for (; node && node !== main; node = node.parentElement) {
    widest = Math.max(widest, node.getBoundingClientRect().width);
  }
  if (node === main && main && widest > 0) report.home_measured = true;
  if (widest > view.innerWidth + 1) report.home_host_w = Math.round(widest);
  return report;
}

export function watchThemeLayout(getDocument: () => Document | null, emit: (code: string, data: SurfaceReport) => void) {
  const active = new Set<string>();
  let handoffReported = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let idle: number | undefined;
  let observed: Window | null = null;
  let unlisten: (() => void) | undefined;
  function measure() {
    idle = undefined;
    try {
      const view = getDocument()?.defaultView;
      if (!view || view.closed) return;
      const history = (globalThis as NavigationGlobals).SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.m_history;
      if (view !== observed) {
        observed?.removeEventListener("resize", schedule);
        unlisten?.();
        active.clear();
        observed = view;
        observed.addEventListener("resize", schedule);
        handoffReported = false;
        unlisten = history?.listen?.(location => {
          if (location?.pathname !== HIDDEN_COLLECTION) handoffReported = false;
          if (location?.pathname === "/library/home" || location?.pathname === HIDDEN_COLLECTION) schedule();
        });
      }
      if (view.document.hidden || !view.innerWidth || !view.innerHeight) return;
      if (!handoffReported && history?.location?.pathname === HIDDEN_COLLECTION) {
        const root = view.document.documentElement;
        const cromo = view.document.querySelector<HTMLElement>("main.cromo");
        // A successful Steam navigation can still leave Cromo's public collections in front.
        const covered = root.hasAttribute("data-cromo-stage") && cromo?.dataset.view === "library" && !cromo.hidden;
        const released = root.hasAttribute("data-cromo-native") && cromo?.hidden;
        if (covered || released) {
          handoffReported = true;
          emit(covered ? "theme_native_page_covered" : "theme_native_page_released", { cromo_visible: !!covered });
        }
      }
      const data = themeLayout(view);
      const signals = themeLayoutSignals(data);
      for (const code of signals) {
        if (!active.has(code)) emit(code, data);
        active.add(code);
      }
      for (const code of active) {
        const measured = code === "theme_viewport_gap" ? data.stage_w !== undefined : data.home_measured;
        if (measured && !signals.includes(code)) {
          active.delete(code);
          emit(code === "theme_viewport_gap" ? "theme_layout_recovered" : "home_host_recovered", data);
        }
      }
    } catch { /* Steam can replace the document while a sample is pending. */ }
  }
  function cancel() {
    clearTimeout(timer);
    if (idle !== undefined) window.cancelIdleCallback(idle);
    idle = undefined;
  }
  function schedule() {
    cancel();
    timer = setTimeout(() => { idle = window.requestIdleCallback?.(measure); }, 1200);
  }
  function stop() {
    cancel();
    observed?.removeEventListener("resize", schedule);
    unlisten?.();
  }
  return { schedule, stop };
}

export function themeSurfaceReport(view: Window | null | undefined): SurfaceReport {
  const doc = view?.document;
  if (!view || !doc) return {};
  const report = themeLayout(view);
  const loop = doc.querySelector("[data-pdc-loop-home]");
  if (loop) {
    const stage = loop.shadowRoot?.querySelector(".stage");
    const canvas = stage?.querySelector<HTMLCanvasElement>("canvas[data-pdc-loop-canvas]");
    report.loop_active = doc.documentElement.hasAttribute("data-pdc-loop-active");
    report.loop_ready = stage?.hasAttribute("data-ready") ?? false;
    report.loop_flat = stage?.hasAttribute("data-flat") ?? false;
    report.loop_lite = loop.hasAttribute("data-lite");
    report.loop_travelling = stage?.hasAttribute("data-travelling") ?? false;
    report.loop_webgl = stage?.hasAttribute("data-gl") ?? false;
    if (canvas) {
      report.loop_canvas_w = canvas.width;
      report.loop_canvas_h = canvas.height;
    }
  }
  // Cromo mounts beside Steam's root, outside the native carousel counted below.
  const cromo = doc.querySelector<HTMLElement>("main.cromo");
  report.cromo_mounted = !!cromo;
  if (cromo) {
    report.cromo_webgl = cromo.dataset.webgl === "true";
    report.cromo_visible = !!rectOf(cromo) && view.getComputedStyle(cromo).visibility === "visible";
    report.cromo_reduced_motion = view.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? null;
    report.cromo_gpu_retries = reportInteger(Number(cromo.dataset.gpuRetries ?? 0));
    report.cromo_ambient = !!report.cromo_visible && !!report.cromo_webgl && cromo.dataset.view === "home"
      && !cromo.dataset.surface && cromo.hasAttribute("data-ambient");
  }
  const navigation = navigationReport();
  if (navigation) report.navigation = navigation;
  const items = [...doc.querySelectorAll(STEAM_HOME_ITEMS)];
  report.home_items = items.length;
  const covers = items.filter((item) => item.getAttribute("data-id") !== LIBRARY_ITEM);
  const first = linkOf(covers[0]);
  const second = linkOf(covers[1]);
  if (first) {
    report.first_w = Math.round(first.width);
    report.first_h = Math.round(first.height);
    report.first_wide = first.width > first.height;
  }
  if (first && second) report.first_overlap = Math.round(first.right - second.left);

  const stage = [...doc.querySelectorAll("[data-hdg-stage-card]")];
  if (stage.length) {
    report.stage_cards = stage.length;
    const face = (card: Element | undefined) => rectOf(card?.querySelector("[data-hdg-stage-face]") ?? card);
    const a = face(stage[0]);
    const b = face(stage[1]);
    if (a && b) report.stage_first_overlap = Math.round(a.right - b.left);
  }

  const more = items.find((item) => item.getAttribute("data-id") === LIBRARY_ITEM);
  const moreBox = rectOf(doc.querySelector('[data-hdg-stage-card="more"] [data-hdg-stage-face]'))
    ?? linkOf(more);
  if (moreBox) {
    report.more_center = Math.round(moreBox.left + moreBox.width / 2 - view.innerWidth / 2);
  }

  const canvases = [...doc.querySelectorAll("#Main canvas")].map(rectOf).filter((rect): rect is DOMRect => !!rect);
  report.main_canvases = canvases.length;
  if (canvases.length) report.main_canvas_h = Math.round(Math.max(...canvases.map((rect) => rect.height)));
  return report;
}
