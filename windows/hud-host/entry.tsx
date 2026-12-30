import { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";

import { IconButton, InspectorGroup, Stepper, ToggleRow } from "../../src/components/editor";
import { NoticeRow } from "../../src/components/NoticeRow";
import { FocusRoot } from "../../src/components/FocusRoot";
import { SUPPORTED_LANGUAGES, registerCatalog, useI18n, type Lang } from "../../src/i18n";
import { editActiveLayout } from "../../src/hud/core/editor";
import { normalizeSettings } from "../../src/hud/core/normalize";
import { groupsOf, metricsOf } from "../../src/hud/core/groups";
import { resolveLayout } from "../../src/hud/core/restyle";
import type { Capabilities, HudSettings, HudSnapshot, HudState } from "../../src/hud/core/types";
import { HudRuntime } from "../../src/hud/steam/runtime";
import { HudStream } from "../../src/hud/steam/stream";
import { openHudEditor } from "../../src/hud/ui/editor/openHudEditor";
import { HUD_EDITOR_STRINGS } from "../../src/hud/ui/editor/strings";
import { ensureFonts } from "../../src/hud/ui/fonts";
import { HudShortcutRow, HudV2Block } from "../../src/hud/ui/HudV2Block";
import { GroupView } from "../../src/hud/ui/pieces";
import { HUD_V2_STRINGS } from "../../src/hud/ui/strings";
import { useHudView } from "../../src/hud/ui/useHudRuntime";
import type { RunningGame } from "../../src/tdp/runningGame";
import { LuPower, LuX } from "react-icons/lu";
import { acceptBackgroundResponse, installBackgroundSource, type BackgroundRequest, type BackgroundResponse } from "./backgrounds";
import { readMacroButtons, shortcutPad, startInput } from "./input";
import { installStyle } from "./style";

type SharedSettings = { settings: HudSettings; capabilities?: Capabilities };
type HostMessage =
  | ({ type: "init"; mode: "overlay" | "editor"; locale?: string; open?: "design"; macroButtons?: boolean } & SharedSettings)
  | ({ type: "settings"; locale?: string; requestId?: number } & SharedSettings)
  | { type: "saveError"; requestId: number }
  | { type: "snapshot"; snapshot: HudSnapshot; capabilities?: Capabilities }
  | { type: "dismiss" }
  | BackgroundResponse;
type WebMessage = { type: "ready" | "painted" | "close" } | { type: "recordShortcut"; active: boolean } | { type: "save"; requestId: number; settings: HudSettings } | BackgroundRequest;
type WebView = {
  postMessage(message: WebMessage): void;
  addEventListener(type: "message", handler: (event: MessageEvent<HostMessage>) => void): void;
};

const webview = (window as Window & { chrome?: { webview?: WebView } }).chrome?.webview;
const post = (message: WebMessage) => webview?.postMessage(message);
const host = document.getElementById("hud")!;
const root = createRoot(host);
let mode: "overlay" | "editor" | undefined;
let locale: Lang = "es";
let openDesign = false;
let unsaved: HudSettings | undefined;
let state: HudState = { settings: normalizeSettings(null), capabilities: {}, fpsSource: "missing" };
let activeGame: RunningGame | null = null;
const gameListeners = new Set<(game: RunningGame | null) => void>();
const snapshotListeners = new Set<(snapshot: HudSnapshot) => void>();
const stream = new HudStream({
  listen(listener) {
    snapshotListeners.add(listener);
    return () => snapshotListeners.delete(listener);
  },
  watch: async () => true,
});
let nextRequestId = 0;
let pending: { id: number; settings: HudSettings; alarm: number; resolve: (settings: HudSettings) => void; reject: (error: Error) => void } | undefined;

function finishSave(requestId: number, saved?: HudSettings) {
  if (pending?.id !== requestId) return;
  const { alarm, settings, resolve, reject } = pending;
  pending = undefined;
  window.clearTimeout(alarm);
  unsaved = saved ? undefined : settings;
  if (saved) resolve(saved);
  else reject(new Error("HUD settings save failed"));
  renderEditor();
}

const runtime = new HudRuntime({
  stream,
  gameSessions: {
    current: () => activeGame,
    subscribe(listener) {
      gameListeners.add(listener);
      return () => gameListeners.delete(listener);
    },
  },
  rpc: {
    ...shortcutPad,
    getState: async () => state,
    save: (settings) => new Promise((resolve, reject) => {
      const id = ++nextRequestId;
      pending = { id, settings, resolve, reject, alarm: window.setTimeout(() => finishSave(id), 8000) };
      post({ type: "save", requestId: id, settings });
    }),
  },
});
let closing = false;
const close = () => {
  if (closing) return;
  closing = true;
  const waiting = pending !== undefined;
  void runtime.whenSaved().then(() => {
    closing = false;
    if (!waiting || !unsaved) post({ type: "close" });
  });
};

let painted = false;
function FirstPaint() {
  useEffect(() => {
    if (painted) return;
    let live = true;
    const frame = requestAnimationFrame(() => { void document.fonts.ready.then(() => requestAnimationFrame(() => {
      if (!live || painted) return;
      painted = true;
      post({ type: "painted" });
    })); });
    return () => { live = false; cancelAnimationFrame(frame); };
  }, []);
  return null;
}

function Overlay({ snapshotReady }: { snapshotReady: boolean }) {
  const view = useHudView(runtime);
  const capabilities = view.state?.capabilities;
  const settings = view.state?.settings;
  const layout = useMemo(() => settings ? resolveLayout(settings) : null, [settings]);
  const watchesEfficiency = !!layout && metricsOf(layout, capabilities).includes("fps_per_watt");
  const [hasEfficiency, setHasEfficiency] = useState(false);
  useEffect(() => {
    if (!watchesEfficiency) return;
    setHasEfficiency(stream.latest()?.values.fps_per_watt != null);
    return stream.subscribe((snapshot) => setHasEfficiency(snapshot.values.fps_per_watt != null));
  }, [watchesEfficiency]);
  const groups = useMemo(() => layout ? groupsOf(layout, capabilities, watchesEfficiency && !hasEfficiency ? "fps_per_watt" : undefined) : [], [layout, capabilities, watchesEfficiency, hasEfficiency]);

  return <>
    {settings?.enabled && groups.map((group) => <GroupView key={group.key} group={group} source={stream} locale={locale} />)}
    {snapshotReady && <FirstPaint />}
  </>;
}

function Editor({ direct, retry }: { direct: boolean; retry?: HudSettings }) {
  const { t } = useI18n();
  const view = useHudView(runtime);
  const settings = view.state?.settings;
  const [limit, setLimit] = useState(false);
  useEffect(() => {
    if (!direct || !settings) return;
    const draft = editActiveLayout(settings, (id) => t("hud2.editor.copyName", { name: t(`hud2.design.${id}`) }));
    if (draft) openHudEditor(runtime, draft);
    else setLimit(true);
    openDesign = false;
    // The request is consumed when the editor first opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [direct]);
  if (!settings) return null;
  const save = (patch: Partial<HudSettings>) => void runtime.save({ ...settings, ...patch });
  const rate = t("hud2.editor.design.rate");
  return <FocusRoot>
    <main className="hud-editor-home">
      <header className="hud-toolbar">
        <h1>{t("hud2.editor.title")}</h1>
        <IconButton label={t("hud.close")} onPress={close}><LuX /></IconButton>
      </header>
      <section className="hud-editor-settings">
        {retry && <NoticeRow tone="warn" action={{ label: t("hud2.retry"), onPress: () => runtime.save(retry) }}>{t("hud.save.error")}</NoticeRow>}
        {limit && <NoticeRow tone="warn">{t("hud2.editor.limit")}</NoticeRow>}
        <div className="hud-options">
          <ToggleRow label={t("hud.show")} leading={<LuPower />} checked={settings.enabled} onChange={(enabled) => save({ enabled })} />
        </div>
        <InspectorGroup label={rate}>
          <Stepper value={settings.rateHz} min={1} max={4} step={1} label={rate}
            format={(value) => t("hud2.editor.design.rateValue", { n: value })}
            decrementLabel={t("hud2.editor.piece.less")} incrementLabel={t("hud2.editor.piece.more")} onChange={(rateHz) => save({ rateHz })} />
        </InspectorGroup>
        <HudShortcutRow runtime={runtime} shortcut={settings.shortcut} />
        <HudV2Block runtime={runtime} />
      </section>
      <FirstPaint />
    </main>
  </FocusRoot>;
}

function adopt(settings: HudSettings, capabilities = state.capabilities, fpsSource = state.fpsSource) {
  state = { settings: { ...normalizeSettings(settings), mode: "v2" }, capabilities, fpsSource };
  runtime.adopt(state);
}

function updateLanguage(tag?: string) {
  const primary = tag?.split("-")[0].toLowerCase();
  if (tag) locale = SUPPORTED_LANGUAGES.find((item) => item.split("-")[0] === primary) ?? "es";
  document.documentElement.lang = locale;
  // The shared full-screen modal renders in its own root and reads the saved locale.
  try { window.localStorage.setItem("panel-de-control-lang", locale); } catch {}
}

function renderEditor() {
  root.render(<Editor direct={openDesign} retry={unsaved} />);
}

let snapshotReady = false;
webview?.addEventListener("message", ({ data }) => {
  if (data.type === "init" && !mode) {
    mode = data.mode;
    updateLanguage(data.locale);
    if (mode === "editor") {
      openDesign = data.open === "design";
      registerCatalog(HUD_V2_STRINGS);
      registerCatalog(HUD_EDITOR_STRINGS);
      installStyle();
      installBackgroundSource(post);
      if (data.macroButtons) readMacroButtons((active) => post({ type: "recordShortcut", active }));
      startInput(close);
    }
    ensureFonts(document);
    adopt(data.settings, data.capabilities);
    runtime.start();
    if (mode === "overlay") {
      void stream.watch(true, []);
      root.render(<Overlay snapshotReady={false} />);
    } else renderEditor();
  } else if (data.type === "settings" && mode) {
    if (mode === "editor" && data.requestId !== undefined && pending?.id !== data.requestId) return;
    updateLanguage(data.locale);
    if (mode === "editor" && data.requestId !== undefined) {
      const saved = { ...normalizeSettings(data.settings), mode: "v2" as const };
      state = { ...state, settings: saved, capabilities: data.capabilities ?? state.capabilities };
      void runtime.refreshCapabilities();
      finishSave(data.requestId, saved);
    } else {
      adopt(data.settings, data.capabilities);
      if (mode === "editor") renderEditor();
    }
  } else if (data.type === "saveError" && mode === "editor") {
    finishSave(data.requestId);
  } else if (data.type === "snapshot" && mode) {
    const { snapshot, capabilities } = data;
    const fpsSource = snapshot.sources.fps;
    if (fpsSource !== state.fpsSource || (capabilities && JSON.stringify(capabilities) !== JSON.stringify(state.capabilities))) {
      state = { ...state, capabilities: capabilities ?? state.capabilities, fpsSource };
      void runtime.refreshCapabilities();
    }
    if (mode === "editor" && (activeGame?.liveAppid ?? null) !== snapshot.appid) {
      activeGame = snapshot.appid === null ? null : { appid: String(snapshot.appid), liveAppid: snapshot.appid, name: String(snapshot.appid) };
      gameListeners.forEach((listen) => listen(activeGame));
    }
    snapshotListeners.forEach((listen) => listen(snapshot));
    if (mode === "overlay" && !snapshotReady) {
      snapshotReady = true;
      root.render(<Overlay snapshotReady />);
    }
  } else if ((data.type === "backgroundCatalog" || data.type === "backgroundImage") && mode === "editor") {
    acceptBackgroundResponse(data);
  } else if (data.type === "dismiss" && mode === "editor") {
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape", cancelable: true }));
  }
});
post({ type: "ready" });
