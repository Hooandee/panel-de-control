import { STEAM_HOME_ITEMS } from "./themeSurfaceReport";

type Surface = { doc: Document; surface: "main" | "qam" };
type Operation = "installing" | "activating" | "deactivating" | "saving";
type RecordEvent = (area: string, action: string, detail: string, ok: boolean) => Promise<unknown>;
export type ThemeInstallCheckpoint =
  | "preparing" | "reloading_css" | "committing" | "rolling_back" | "rollback_verified";
type Checkpoint = (phase: ThemeInstallCheckpoint) => void;
type Observation = ((ok: boolean) => void) & { checkpoint: Checkpoint };
type Begin = (operation: Operation, theme?: string) => Observation;
type Mark = (phase: string, fields?: Record<string, unknown>, ok?: boolean) => void;

let begin: Begin | undefined;

export function beginThemeObservation(operation: Operation, theme?: string) {
  return begin?.(operation, theme);
}

const CSS_LOADER_STYLE = "style.css-loader-style";

// Whether CSS Loader had injected anything when the user pressed again tells a theme that never
// painted apart from one that painted and was then switched off.
function cssLoaderStyles(doc: Document): number | null {
  try {
    return doc.querySelectorAll(CSS_LOADER_STYLE).length;
  } catch {
    return null;
  }
}

type SubscribeQam = (handler: (doc: Document) => void) => () => void;

function visibility(view: Window, element: Element | null): "absent" | "hidden" | "visible" {
  if (!element) return "absent";
  const box = element.getBoundingClientRect();
  if (box.width <= 0 || box.height <= 0 || box.right <= 0 || box.bottom <= 0
      || box.left >= view.innerWidth || box.top >= view.innerHeight) return "hidden";
  if (view.getComputedStyle(element).visibility === "hidden") return "hidden";
  for (let node: Element | null = element; node; node = node.parentElement) {
    const style = view.getComputedStyle(node);
    if (style.display === "none" || parseFloat(style.opacity) < 0.05) return "hidden";
  }
  return "visible";
}

function steamHomeVisibility(view: Window, doc: Document): "absent" | "hidden" | "visible" {
  const items = doc.querySelectorAll(STEAM_HOME_ITEMS);
  if (!items.length) return "absent";
  for (const item of items) {
    if (visibility(view, item) === "visible") return "visible";
  }
  return "hidden";
}

function duoMainState({ doc, surface }: Surface): Record<string, unknown> {
  const view = doc.defaultView;
  if (surface !== "main" || !view) return {};
  try {
    return {
      documentHidden: doc.hidden,
      settings: visibility(view, doc.querySelector("[data-pdc-theme-settings]")),
      duoHome: visibility(view, doc.querySelector("[data-pdc-hyb-home]")),
      steamHome: steamHomeVisibility(view, doc),
      nativeHomeMasked: Boolean(doc.querySelector("[data-pdc-hyb-host], [data-pdc-hyb-native-home]")),
      focus: visibility(view, doc.activeElement === doc.body ? null : doc.activeElement),
      launchCover: visibility(view, doc.querySelector("[data-pdc-hyb-launch]")),
      accountCover: visibility(view, doc.querySelector("[data-pdc-hyb-account-transition]")),
    };
  } catch {
    return { visibilityUnavailable: true };
  }
}

function watchDocuments(
  docs: Surface[], mark: Mark, inspect: (surface: Surface) => Record<string, unknown>,
  subscribeQam?: SubscribeQam,
  recoverMain?: () => Surface[],
): () => void {
  const watched = new Map<Surface["surface"], { doc: Document; release: () => void }>();
  let unsubscribe: (() => void) | undefined;
  let inputSeen = false;
  let mainRetry: ReturnType<typeof setInterval> | undefined;
  const rendered = new Set<Surface["surface"]>();
  const stop = () => {
    clearTimeout(timer);
    clearInterval(mainRetry);
    unsubscribe?.();
    for (const { release } of watched.values()) release();
    watched.clear();
  };
  const timer = setTimeout(() => {
    mark("expired", { inputSeen });
    stop();
  }, 120_000);
  const attach = ({ doc, surface }: Surface) => {
    const previous = watched.get(surface);
    if (previous?.doc === doc) return;
    previous?.release();
    watched.delete(surface);
    if ([...watched.values()].some((entry) => entry.doc === doc)) return;
    const view = doc.defaultView;
    if (!view) return;
    const releases: Array<() => void> = [];
    watched.set(surface, { doc, release: () => {
      for (const release of releases.splice(0)) {
        try { release(); } catch {}
      }
    } });
    // Steam can destroy either window as the menu closes.
    try {
      const frame = view.requestAnimationFrame(() => {
        if (rendered.has(surface)) return;
        rendered.add(surface);
        mark("frame", { surface, styles: cssLoaderStyles(doc), ...inspect({ doc, surface }) });
      });
      releases.push(() => view.cancelAnimationFrame(frame));
      const input = (event: Event) => {
        if (inputSeen || (!event.isTrusted && event.type !== "vgp_onbuttondown")) return;
        inputSeen = true;
        mark("input", { surface, type: event.type, styles: cssLoaderStyles(doc) });
        try {
          const focus = doc.activeElement;
          const next = view.requestAnimationFrame(() => {
            try {
              mark("input_frame", { surface, focusChanged: doc.activeElement !== focus, ...inspect({ doc, surface }) });
            } catch { mark("observation_unavailable", { surface }); }
            finally { stop(); }
          });
          releases.push(() => view.cancelAnimationFrame(next));
        } catch { /* The expiry still records that input was delivered. */ }
      };
      for (const type of ["vgp_onbuttondown", "keydown", "pointerdown"]) {
        doc.addEventListener(type, input, { capture: true, passive: true });
        releases.push(() => doc.removeEventListener(type, input, true));
      }
    } catch { mark("observation_unavailable", { surface }); }
  };
  try {
    docs.forEach(attach);
    if (recoverMain && !watched.has("main")) {
      mainRetry = setInterval(() => {
        try {
          recoverMain().forEach(attach);
          if (watched.has("main")) clearInterval(mainRetry);
        } catch { /* The Steam window is still being replaced. */ }
      }, 500);
    }
    unsubscribe = subscribeQam?.((doc) => attach({ doc, surface: "qam" }));
    if (!watched.size) mark("observation_unavailable");
  } catch { mark("observation_unavailable"); }
  return stop;
}

export function configureThemeInteractionJournal(
  getDocuments: () => Surface[], record: RecordEvent, subscribeQam?: SubscribeQam,
): () => void {
  let sequence = 0;
  let cancel: (() => void) | undefined;
  const start: Begin = (operation, theme) => {
    cancel?.();
    const attempt = ++sequence;
    const started = performance.now();
    const mark: Mark = (phase, fields = {}, ok = true) => {
      try {
        const elapsedMs = Math.round(performance.now() - started);
        const detail = JSON.stringify({ attempt, operation, ...(theme ? { theme } : {}), phase, elapsedMs, ...fields });
        void record("themes", "theme_interaction", detail, ok).catch(() => undefined);
      } catch {}
    };
    const inspect = theme === "hooandee-duo" ? duoMainState : () => ({});
    const mainState = () => {
      try {
        const main = getDocuments().find((entry) => entry.surface === "main");
        return main ? { styles: cssLoaderStyles(main.doc), ...inspect(main) } : { windowMissing: true };
      } catch { return {}; }
    };
    mark("started", mainState());
    const finish = (ok: boolean) => {
      if (attempt !== sequence) return;
      if (!ok) {
        mark("failed", theme === "hooandee-duo" ? mainState() : {}, false);
      } else {
        mark("completed");
      }
      if (!ok && theme !== "hooandee-duo") return;
      const settled = theme === "hooandee-duo"
        ? setTimeout(() => mark("settled", mainState()), 4_000)
        : undefined;
      let stopWatching: (() => void) | undefined;
      cancel = () => { clearTimeout(settled); stopWatching?.(); };
      try {
        const docs = getDocuments();
        stopWatching = watchDocuments(docs, mark, inspect, subscribeQam, theme === "hooandee-duo" ? getDocuments : undefined);
      } catch { mark("observation_unavailable"); }
    };
    const checkpoint: Checkpoint = (phase) => {
      if (attempt === sequence && theme === "hooandee-duo") mark(phase, mainState());
    };
    return Object.assign(finish, { checkpoint });
  };
  begin = start;
  return () => {
    sequence++;
    cancel?.();
    if (begin === start) begin = undefined;
  };
}
