import { Focusable, TextField } from "@decky/ui";
import { FC, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { LuLayers, LuPalette, LuPanelRightClose, LuPanelRightOpen, LuPencil, LuPlus, LuShapes, LuZoomIn, LuZoomOut } from "react-icons/lu";

import { ActionButton, FullscreenFrame, IconButton, TabStrip, useEditHistory, useEditorControls, useLive, useToast, type PadHint } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { focusControl } from "../../../navigation/refocusWhenRemoved";
import { theme } from "../../../theme";
import { FIRST_SHAPE } from "../../core/catalog";
import { addPiece, duplicatePiece, movePiece, movesWith, removePiece, setMode, type PieceSpec } from "../../core/editor";
import { applyTemplateStyle, replaceWithTemplate, resolveLayout } from "../../core/restyle";
import { recolorAccent } from "../../core/accent";
import { type Draft, withDraft } from "../../core/draft";
import { type GalleryId } from "../../core/gallery";
import { metricsOf } from "../../core/groups";
import { MAX_PIECES } from "../../core/limits";
import { moveLayer, selectionAfterRemoval, setHidden, stepSelection } from "../../core/layers";
import { nextQuickSize, resetSizes, scaleSizes, setSize } from "../../core/resize";
import { createSampleSource } from "../../core/sampleStream";
import type { HudLayout, MetricId } from "../../core/types";
import type { HudRuntime } from "../../steam/runtime";
import { ensureFonts } from "../fonts";
import type { LiveSource } from "../pieces";
import { useHudView } from "../useHudRuntime";
import { AddTab } from "./AddTab";
import { IDLE, controlStep, type ControlEvent, type ControlState } from "./canvasControl";
import { BackgroundSheet, BgThumb, bgName } from "./BackgroundSheet";
import { DesignTab, meanSize } from "./DesignTab";
import { LayersTab, pieceName } from "./LayersTab";
import { padCommand } from "./padMap";
import { PieceTab } from "./PieceTab";
import { usePreviewBackground } from "./previewBackground";
import { ShareSheet } from "./ShareSheet";
import { screenAspect } from "./screen";
import { StartStep } from "./sheets";
import { MAX_ZOOM, MIN_ZOOM, Stage, measuredAnchors, type Measured, type PadEvent } from "./Stage";

const ZOOM_STEPS = [MIN_ZOOM, 1.5, 2, 3, MAX_ZOOM];

const SAVE_DELAY_MS = 600;
const COALESCE_MS = 700;

/** What the editor needs from whoever opened it, and what it leaves behind for them. */
export interface EditorSession {
  runtime: HudRuntime;
  original: Draft;
  /** The design did not exist before this editor: closing without using it takes it back. */
  created: boolean;
  previousActive: string;
  /** Kept up to date by the editor so the opener can save it when the editor goes away. */
  latest: Draft;
  used: boolean;
}

type Tab = "piece" | "add" | "layers" | "design";
type Step = "start" | "edit";

// Themes style every dialog field with !important (Duo: [data-pdc-hyb-entry] .DialogInput, 0,2,0); the repeated class outranks them.
const T = "[data-pdc-editor] .pdc-hud-title.pdc-hud-title";
/** The name reads as a title: no box of its own until it has the focus, then the editor's focus pair. */
const titleCss = () => `
${T} > div { margin: 0 !important; padding: 0 !important; background: transparent !important; border: 0 !important; box-shadow: none !important; }
${T} input { background: transparent !important; text-align: start !important; width: 100% !important; border: 0 !important; box-shadow: none !important; outline: none !important; height: 1.6em !important;
  padding: 0 10px 0 calc(${theme.ev.fontHeader} * 0.7 + 16px) !important; font-size: ${theme.ev.fontHeader} !important; font-weight: 500 !important; color: ${theme.ev.text} !important; text-overflow: ellipsis;
  border-radius: ${theme.ev.radiusSm} !important; }
${T} input:is(.gpfocus, :focus) { background: ${theme.ev.focusFill} !important; color: ${theme.ev.focusText} !important; }
${T}:is(.gpfocuswithin, :focus-within) > svg { color: ${theme.ev.focusText} !important; }
`;

/** The first control of a column that holds no control of its own (a row, not the group around it). */
const firstControl = (body: HTMLElement | null | undefined): HTMLElement | undefined =>
  body ? Array.from(body.querySelectorAll<HTMLElement>(".Focusable, .DialogButton")).find((element) => !element.querySelector(".Focusable, .DialogButton")) : undefined;

const PAD_CONTEXT: (mode: ControlState["mode"]) => string = (mode) => (mode === "grab" ? "drop" : mode === "pick" ? "grab" : "pick");

export const HudEditor: FC<{ session: EditorSession; start?: boolean }> = ({ session, start = false }) => {
  const { t, lang } = useI18n();
  const { runtime } = session;
  const { close, leave, markDirty } = useEditorControls();
  const view = useHudView(runtime);
  const capabilities = view.state?.capabilities ?? {};
  const history = useEditHistory<Draft>(session.original, { limit: 80 });
  const draft = history.present;
  const layout = draft.layout;
  // A blank design has no size yet: the first pieces it gets set the 100 %.
  const [scaleBase, setScaleBase] = useState<number | null>(() => (draft.layout.pieces.length ? meanSize(draft.layout) : null));
  useEffect(() => { if (scaleBase === null && layout.pieces.length) setScaleBase(meanSize(layout)); }, [scaleBase, layout]);
  const [selected, setSelected] = useState<string | null>(null);
  const [mode, setPadMode] = useState<ControlState["mode"]>("idle");
  const [tab, setTab] = useState<Tab>(session.original.layout.pieces.length ? "design" : "add");
  const [step, setStep] = useState<Step>(start ? "start" : "edit");
  // Starting over from the Design tab can go back to the canvas; a new design's first step leaves the editor instead.
  const [restarting, setRestarting] = useState(false);
  const [zone, setZone] = useState<"stage" | "inspector" | "top">("stage");
  const toast = useToast();
  const [pickingBackground, setPickingBackground] = useState(false);
  const [sharing, setSharing] = useState(false);
  const measured = useRef<Measured>({ boxes: {}, groups: {} });
  const lastEdit = useRef({ key: "", at: 0 });
  const root = useRef<HTMLDivElement>(null);
  const aspect = useMemo(screenAspect, []);
  const game = view.game;

  session.latest = draft;

  useLayoutEffect(() => {
    if (root.current) ensureFonts(root.current.ownerDocument);
  }, []);

  // Undoing every change makes the editor clean again: B leaves without asking.
  const pristine = history.pristine;
  useEffect(() => { markDirty(!pristine); }, [markDirty, pristine]);
  const saved = useRef(draft);
  useEffect(() => {
    if (draft === saved.current) return undefined;
    const timer = window.setTimeout(() => {
      const current = runtime.snapshot().state?.settings;
      if (!current || !(session.created || current.layouts[draft.layout.id])) return;
      saved.current = draft;
      void runtime.save(withDraft(current, draft, false));
    }, SAVE_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [draft, runtime, session.created]);

  const sample = useMemo(() => createSampleSource(capabilities), [capabilities]);
  const liveAppid = game?.liveAppid ?? null;
  const source = useMemo<LiveSource>(() => (liveAppid !== null ? { latest: () => runtime.stream.latest() ?? sample.latest(), subscribe: (listener) => runtime.stream.subscribe(listener) } : sample), [liveAppid, runtime, sample]);

  const preview = usePreviewBackground(liveAppid);
  const metricsKey = metricsOf(layout, capabilities).join(",");
  useEffect(() => {
    if (liveAppid === null) return undefined;
    void runtime.stream.watch(true, metricsKey ? (metricsKey.split(",") as MetricId[]) : [], liveAppid);
    return undefined;
  }, [runtime, liveAppid, metricsKey]);
  useEffect(() => () => {
    // The overlay watches for itself while it is on screen: hand the stream back to the design in use.
    const settings = runtime.snapshot().state?.settings;
    const running = runtime.snapshot().game;
    if (settings?.enabled && settings.mode === "v2" && running) void runtime.stream.watch(true, metricsOf(resolveLayout(settings)), running.liveAppid);
    else void runtime.stream.watch(false, []);
  }, [runtime]);

  const change = useLive((next: HudLayout, key?: string) => {
    const now = Date.now();
    // Presses of one stepper in a row are one step of history.
    const sameRun = !!key && lastEdit.current.key === key && now - lastEdit.current.at < COALESCE_MS;
    lastEdit.current = { key: key ?? "", at: now };
    const apply = (current: Draft): Draft => ({ ...current, layout: next });
    if (sameRun) history.replace(apply); else history.push(apply);
  });
  const beginDrag = useLive(() => { releaseGrab(); history.begin(); });
  const tx = useMemo(() => ({
    begin: beginDrag,
    replace: (next: HudLayout) => history.replace((current) => ({ ...current, layout: next })),
    commit: () => history.commit(),
  // history's functions are stable; the object is not.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }), [beginDrag, history.replace, history.commit]);

  useEffect(() => {
    if (selected && !layout.pieces.some((piece) => piece.id === selected)) {
      setSelected(null);
      setPadMode("idle");
    }
  }, [layout, selected]);

  const releaseGrab = () => {
    if (mode !== "grab") return;
    history.commit();
    setPadMode("pick");
  };
  const select = (id: string | null) => {
    if (mode === "grab" && id !== selected) releaseGrab();
    setSelected(id);
    if (id) setTab((current) => (current === "layers" || current === "piece" ? current : "piece"));
  };

  const canvasPad = (event: ControlEvent, pad?: PadEvent): boolean => {
    const state: ControlState = mode === "idle" || !selected ? IDLE : { mode, selected };
    const points = layout.pieces.filter((piece) => measured.current.boxes[piece.id]).map((piece) => {
      const box = measured.current.boxes[piece.id];
      return { code: piece.id, x: box.left + box.width / 2, y: box.top + box.height / 2 };
    });
    const step = controlStep(state, event, points, selected);
    const action = step.action;
    setPadMode(step.state.mode);
    if (action?.type === "select") select(action.id);
    if (action?.type === "grab") {
      history.begin();
      if (movesWith(layout, action.id) > 1) toast.show(t("hud2.editor.toast.groupMoves", { design: t("hud2.editor.tab.design") }));
    }
    // Zoomed in, each press moves less: the same distance on screen, finer in the design.
    if (action?.type === "move") history.replace((current) => ({ ...current, layout: movePiece(current.layout, action.id, action.dx / zoom, action.dy / zoom) }));
    if (action?.type === "drop") history.commit();
    if (step.consumed && pad) {
      pad.preventDefault();
      pad.stopPropagation();
    }
    return step.consumed;
  };

  // The editor opens on the stage, where A picks a piece: Steam would otherwise enter at the header's name field.
  // An empty design has nothing to pick, so it opens on the first piece to add instead.
  const empty = layout.pieces.length === 0;
  useEffect(() => {
    if (step !== "edit") return undefined;
    const win = root.current?.ownerDocument.defaultView ?? window;
    const timers = [0, 150, 400].map((delay) => win.setTimeout(() => {
      if (delay && root.current?.contains(win.document.activeElement)) return;
      const target = empty
        ? firstControl(root.current?.querySelector<HTMLElement>("[data-inspector-body]"))
        : root.current?.querySelector<HTMLElement>("[data-pdc-editor-canvas]");
      if (target && !target.classList.contains("gpfocus")) focusControl(target);
    }, delay));
    return () => timers.forEach((timer) => win.clearTimeout(timer));
    // Only on entering the editor: adding the first piece moves the focus on its own.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step]);

  // The pressed row goes with the Add tab: without a target Steam drops the focus on whatever comes nearest (a swatch).
  const focusPieceTop = useRef(false);
  const add = (spec: PieceSpec) => {
    const result = addPiece(layout, spec, selected ?? undefined);
    if (!result.id) return;
    change(result.layout);
    setSelected(result.id);
    setTab("piece");
    focusPieceTop.current = true;
  };
  useLayoutEffect(() => {
    if (!focusPieceTop.current || tab !== "piece") return;
    focusPieceTop.current = false;
    const body = root.current?.querySelector<HTMLElement>("[data-inspector-body]");
    if (!body) return;
    body.scrollTop = 0;
    focusControl(firstControl(body));
  }, [tab, selected]);
  const duplicate = () => {
    if (!selected) return;
    const result = duplicatePiece(layout, selected);
    if (!result.id) return;
    change(result.layout);
    setSelected(result.id);
  };
  const remove = (id: string) => {
    if (id === selected) {
      setSelected(selectionAfterRemoval(layout, id));
      setPadMode("idle");
    }
    change(removePiece(layout, id));
  };
  const quickSize = () => {
    const piece = layout.pieces.find((candidate) => candidate.id === selected);
    if (piece) change(setSize(layout, piece.id, nextQuickSize(piece.style.size)), `quick:${piece.id}`);
  };
  const stepPiece = (step: -1 | 1) => {
    const id = stepSelection(layout, selected, step);
    if (!id) return;
    setSelected(id);
    if (mode === "idle") setPadMode("pick");
  };
  const use = () => {
    if (session.used) return;
    session.used = true;
    session.latest = draft;
    close();
  };

  // The piece tab edits the chosen piece: opened with none chosen, it takes the first one instead of showing an empty page.
  const openTab = (next: Tab) => {
    if (next === "piece" && !selected && layout.pieces.length) setSelected(layout.pieces[0].id);
    setTab(next);
  };

  const undo = () => { lastEdit.current = { key: "", at: 0 }; history.undo(); };
  const redo = () => { lastEdit.current = { key: "", at: 0 }; history.redo(); };
  const covered = step === "start" || pickingBackground || sharing;

  // The view of the stage, not the design: neither is saved nor undone.
  const [zoom, setZoom] = useState(MIN_ZOOM);
  const [panelHidden, setPanelHidden] = useState(false);
  const zoomBy = (step: 1 | -1) => setZoom((now) => {
    const next = step > 0 ? ZOOM_STEPS.find((level) => level > now + 0.01) : [...ZOOM_STEPS].reverse().find((level) => level < now - 0.01);
    return next ?? now;
  });
  const cycleZoom = () => setZoom((now) => ZOOM_STEPS.find((level) => level > now + 0.01) ?? MIN_ZOOM);
  const togglePanel = () => {
    const leaving = !panelHidden && zone === "inspector";
    setPanelHidden(!panelHidden);
    // Hiding the panel the focus is in hands it to the stage.
    if (leaving) root.current?.ownerDocument.defaultView?.requestAnimationFrame(() => focusControl(root.current?.querySelector<HTMLElement>("[data-pdc-editor-canvas]") ?? undefined));
  };

  const shortcuts = {
    button: useLive((event: PadEvent) => {
      if (covered) return;
      const command = padCommand(event.detail.button);
      if (!command) return;
      event.preventDefault();
      event.stopPropagation();
      releaseGrab();
      if (command === "undo") undo();
      else if (command === "redo") redo();
      else if (command === "background") preview.cycle();
      else if (command === "zoom") cycleZoom();
      else if (command === "panel") togglePanel();
      else stepPiece(command === "next" ? 1 : -1);
    }),
    duplicate: useLive(() => { if (covered) return; releaseGrab(); duplicate(); }),
    size: useLive(() => { if (covered) return; releaseGrab(); quickSize(); }),
    use: useLive(() => { if (!covered) use(); }),
  };

  const shown = useMemo<HudLayout>(() => (layout.pieces.some((piece) => piece.hidden)
    ? { ...layout, pieces: layout.pieces.map((piece) => (piece.hidden ? { ...piece, hidden: false, style: { ...piece.style, opacity: piece.style.opacity * 0.25 } } : piece)) }
    : layout), [layout]);

  const full = layout.pieces.length >= MAX_PIECES;
  const current = layout.pieces.find((piece) => piece.id === selected);

  const idle = mode === "idle";
  const pad = (glyph: string, key: string): PadHint => ({ glyph, label: t(key) });
  // What the gamepad does here first, then the actions that are always on the footer (and pressed by touch there).
  const context: PadHint[] = zone !== "stage"
    ? tab === "layers" && zone === "inspector" ? [pad("A", "hud2.editor.legend.pick"), pad("X", "hud2.editor.legend.toggleHidden"), pad("Y", "hud2.editor.remove")] : [pad("A", "hud2.editor.legend.pick")]
    : mode === "grab"
      ? [pad("A", "hud2.editor.legend.drop"), pad("✚", "hud2.editor.legend.move"), pad("Y", "hud2.editor.legend.size")]
      : idle
        ? [pad("A", "hud2.editor.legend.pick"), pad("L1 R1", "hud2.editor.tab.piece"), { glyph: "L3", label: t("hud2.editor.legend.zoom"), onPress: cycleZoom }, { glyph: "R3", label: t("hud2.editor.legend.panel"), onPress: togglePanel }]
        : [pad("A", "hud2.editor.legend.grab"), pad("X", "hud2.editor.legend.duplicate")];
  const hints: PadHint[] = [
    ...context,
    { glyph: "L2", label: t("hud2.editor.undo"), onPress: () => { releaseGrab(); undo(); }, disabled: !history.canUndo },
    { glyph: "R2", label: t("hud2.editor.redo"), onPress: () => { releaseGrab(); redo(); }, disabled: !history.canRedo },
    { glyph: "⧉", label: t("hud2.editor.legend.background"), onPress: () => { preview.cycle(); } },
    { glyph: "≡", label: t("hud2.editor.legend.use"), ariaLabel: t("hud2.editor.use"), onPress: use },
    zone === "stage" && !idle
      ? pad("B", mode === "grab" ? "hud2.editor.legend.drop" : "hud2.editor.legend.done")
      : { glyph: "B", label: t("hud2.editor.legend.back"), ariaLabel: t("hud2.editor.back"), onPress: leave },
  ];

  const stage = ({ width, height }: { width: number; height: number }) => (
    <Stage
      layout={layout} shown={shown} selected={selected} mode={mode} source={source} capabilities={capabilities} locale={lang} width={width} height={height} zoom={zoom} onZoom={setZoom}
      background={preview.background} emptyText={t("hud2.editor.stage.empty")}
      labels={{ resize: t("hud2.editor.resize"), ok: t(`hud2.editor.legend.${PAD_CONTEXT(mode)}`), cancel: t(mode === "grab" ? "hud2.editor.legend.drop" : "hud2.editor.legend.done") }}
      footer={{ secondary: t("hud2.editor.legend.duplicate"), options: t("hud2.editor.legend.size"), menu: t("hud2.editor.use") }}
      tx={tx} onSelect={select} onPad={canvasPad}
      onPadBlur={() => { releaseGrab(); setPadMode("idle"); }}
      onMeasured={(next) => { measured.current = next; }}
    />
  );

  // Under the stage: what is selected (its actions are in the Piece tab and on the gamepad), and what the design is
  // drawn on, one press away from every alternative.
  const stageFooter = (
    <div style={{ display: "flex", alignItems: "center", gap: theme.space.sm, height: "100%", minWidth: 0, fontSize: theme.ev.fontBody, color: theme.ev.text }}>
      {current && <span style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{pieceName(current, t)}</span>}
      {current && <span style={{ flex: "0 0 auto", color: theme.ev.textMuted, fontVariantNumeric: "tabular-nums" }}>{layout.pieces.indexOf(current) + 1}/{layout.pieces.length}</span>}
      <span style={{ flex: "1 1 0" }} />
      <ActionButton label={bgName(preview.current, t)} icon={<BgThumb source={preview.current} width={32} height={18} />} onPress={() => setPickingBackground(true)} />
    </div>
  );
  const status = (
    <span style={{ display: "flex", alignItems: "center", gap: theme.space.sm }}>
      <span aria-hidden style={{ width: 8, height: 8, borderRadius: theme.shape.round, flex: "0 0 auto", background: liveAppid !== null ? theme.color.ok : theme.ev.textMuted }} />
      {t(liveAppid !== null ? "hud2.editor.stage.live" : "hud2.editor.stage.sample")}
    </span>
  );

  const tabs = (
    <TabStrip<Tab> value={tab} onChange={openTab}
      options={[
        { value: "piece", label: t("hud2.editor.tab.piece"), icon: <LuShapes /> }, { value: "add", label: t("hud2.editor.tab.add"), icon: <LuPlus /> },
        { value: "layers", label: t("hud2.editor.tab.layers"), icon: <LuLayers /> }, { value: "design", label: t("hud2.editor.tab.design"), icon: <LuPalette /> },
      ]} />
  );

  const inspector = (
    <>
      {tab === "piece" && <PieceTab layout={layout} selected={selected} capabilities={capabilities} locale={lang} onChange={change} full={full} onDuplicate={duplicate} onRemove={remove} />}
      {tab === "add" && <AddTab capabilities={capabilities} full={full} onAdd={(metric) => add({ kind: "metric", metric, shape: FIRST_SHAPE[metric] })} onText={() => add({ kind: "text", text: t("hud2.editor.add.textDefault") })} />}
      {tab === "layers" && (
        <LayersTab layout={layout} capabilities={capabilities} selected={selected} onSelect={(id) => { setSelected(id); setPadMode("idle"); }}
          onHide={(id, hidden) => change(setHidden(layout, id, hidden))} onMove={(id, delta) => change(moveLayer(layout, id, delta))} onRemove={remove} />
      )}
      {tab === "design" && (
        <DesignTab
          layout={layout} capabilities={capabilities} rateHz={draft.rateHz} scaleBase={scaleBase ?? meanSize(layout)}
          onMode={(next) => change(setMode(layout, next, measuredAnchors(layout, measured.current)))}
          onTemplate={(id) => { change(applyTemplateStyle(layout, id)); toast.show(t("hud2.editor.toast.styled")); }}
          onScale={(factor) => change(scaleSizes(layout, factor), "scale")}
          onResetSizes={() => change(resetSizes(layout))}
          onAccent={(color, from, sliding) => change(recolorAccent(layout, color, from), sliding ? "accent" : undefined)}
          onGap={(gap) => change({ ...layout, gap: Math.round(gap * 10) / 10 }, "gap")}
          onRate={(rateHz) => history.push((currentDraft) => ({ ...currentDraft, rateHz }))}
          onShare={() => setSharing(true)}
          onRestart={() => { setRestarting(true); setStep("start"); }}
        />
      )}
    </>
  );

  // Enter confirms the name and B stops editing it: neither reaches the shell, whose B asks to discard the changes.
  const nameBox = useRef<HTMLDivElement>(null);
  const nameEditing = () => {
    const box = nameBox.current;
    const active = box?.ownerDocument.activeElement;
    return !!box && !!active && active.tagName === "INPUT" && box.contains(active);
  };
  const endNameEdit = (event: { preventDefault: () => void; stopPropagation: () => void }) => {
    if (!nameEditing()) return;
    event.preventDefault();
    event.stopPropagation();
    (nameBox.current?.ownerDocument.activeElement as HTMLElement).blur();
  };
  const topTitle = (
    <Focusable ref={nameBox as never} className="pdc-hud-title" onCancelButton={endNameEdit as never}
      onKeyDown={((event: KeyboardEvent) => { if (event.key === "Enter") endNameEdit(event); }) as never}
      style={{ position: "relative", width: "100%", maxWidth: "60%", minWidth: 0 }}>
      <style>{titleCss()}</style>
      <TextField value={layout.name} spellCheck={false} autoCorrect="off" aria-label={t("hud2.editor.design.name")} onChange={(event) => change({ ...layout, name: event.target.value.slice(0, 40) }, "name")} />
      <LuPencil aria-hidden style={{ position: "absolute", left: 8, top: "50%", transform: "translateY(-50%)", fontSize: `calc(${theme.ev.fontHeader} * 0.7)`, color: theme.ev.textMuted, pointerEvents: "none" }} />
    </Focusable>
  );
  const viewControls = (
    <>
      <IconButton label={t("hud2.editor.zoomOut")} disabled={zoom <= MIN_ZOOM} onPress={() => zoomBy(-1)}><LuZoomOut /></IconButton>
      <span aria-live="polite" style={{ minWidth: "3.5em", textAlign: "center", fontSize: theme.ev.fontCaption, color: theme.ev.textMuted, fontVariantNumeric: "tabular-nums" }}>{Math.round(zoom * 100)} %</span>
      <IconButton label={t("hud2.editor.zoomIn")} disabled={zoom >= MAX_ZOOM} onPress={() => zoomBy(1)}><LuZoomIn /></IconButton>
      <IconButton label={t(panelHidden ? "hud2.editor.panel.show" : "hud2.editor.panel.hide")} onPress={togglePanel}>{panelHidden ? <LuPanelRightOpen /> : <LuPanelRightClose />}</IconButton>
    </>
  );
  return (
    <Focusable
      ref={root as never}
      flow-children="column"
      onButtonDown={shortcuts.button as never}
      onSecondaryButton={shortcuts.duplicate as never}
      onSecondaryActionDescription={covered ? undefined : t("hud2.editor.legend.duplicate")}
      onOptionsButton={shortcuts.size as never}
      onOptionsActionDescription={covered ? undefined : t("hud2.editor.legend.size")}
      onMenuButton={shortcuts.use as never}
      onMenuActionDescription={covered ? undefined : t("hud2.editor.use")}
      style={{ position: "absolute", inset: 0 }}
    >
      {step === "start" ? (
        <StartStep capabilities={capabilities} onBack={restarting ? () => { setRestarting(false); setStep("edit"); } : undefined}
          onPick={(id: GalleryId | null) => {
            if (id) {
              const forked = { ...draft, layout: replaceWithTemplate(layout, id) };
              // The first template is where the design starts: undo never goes back to the empty draft. Starting over from Design stays an undoable step.
              if (restarting) change(forked.layout); else history.reset(forked);
              setScaleBase(meanSize(forked.layout));
              setSelected(null);
              setPadMode("idle");
            }
            setTab(id ? "design" : "add");
            setRestarting(false);
            setStep("edit");
          }} />
      ) : (
        <FullscreenFrame
          aspect={aspect}
          title={topTitle}
          titleTrailing={viewControls}
          stage={stage}
          stageFooter={stageFooter}
          inspectorHeader={tabs}
          inspector={inspector}
          inspectorHidden={panelHidden}
          hints={hints}
          status={status}
          toast={toast.text}
          onFocusZone={setZone}
        >
          {sharing && <ShareSheet layout={layout} capabilities={capabilities} onApply={change} onClose={() => setSharing(false)} />}
          {pickingBackground && (
            <BackgroundSheet shots={preview.shots} games={preview.games} choice={preview.choice} liveAppid={liveAppid} onPick={preview.setChoice} onBack={() => setPickingBackground(false)} />
          )}
        </FullscreenFrame>
      )}
    </Focusable>
  );
};
