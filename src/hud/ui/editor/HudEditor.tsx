import { Focusable } from "@decky/ui";
import { FC, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { LuCopy, LuRedo2, LuSave, LuTrash2, LuUndo2 } from "react-icons/lu";

import { EditorShell, IconButton, PadLegend, Segmented, useEditHistory, useEditorControls, useLive, type PadHint } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { gameHero } from "../../../ambient/steam/librarySources";
import { theme } from "../../../theme";
import { MAX_PIECES, addPiece, duplicatePiece, movePiece, removePiece, setMode, type PieceSpec } from "../../core/editor";
import { applyTemplateStyle, replaceWithTemplate } from "../../core/restyle";
import { type Draft, withDraft } from "../../core/draft";
import { type GalleryId } from "../../core/gallery";
import { metricsOf } from "../../core/groups";
import { moveLayer, selectionAfterRemoval, setHidden, stepSelection } from "../../core/layers";
import { SCENES } from "../../core/palettes";
import { nextQuickSize, scaleSizes, setSize } from "../../core/resize";
import { createSampleSource } from "../../core/sampleStream";
import { resolveLayout } from "../../core/gallery";
import type { HudLayout, MetricId } from "../../core/types";
import type { HudRuntime } from "../../steam/runtime";
import { ensureFonts } from "../fonts";
import type { LiveSource } from "../pieces";
import { useHudView } from "../useHudRuntime";
import { AddTab } from "./AddTab";
import { IDLE, controlStep, type ControlEvent, type ControlState } from "./canvasControl";
import { DesignTab, type SceneChoice } from "./DesignTab";
import { LayersTab, pieceName } from "./LayersTab";
import { padCommand } from "./padMap";
import { PieceTab } from "./PieceTab";
import { screenAspect } from "./screen";
import { ImportSheet, StartSheet } from "./sheets";
import { Stage, measuredAnchors, type Measured, type PadEvent } from "./Stage";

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
type Sheet = "start" | "import" | null;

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
  const [selected, setSelected] = useState<string | null>(null);
  const [mode, setPadMode] = useState<ControlState["mode"]>("idle");
  const [tab, setTab] = useState<Tab>(session.original.layout.pieces.length ? "design" : "add");
  const [sheet, setSheet] = useState<Sheet>(start ? "start" : null);
  const [scene, setScene] = useState<SceneChoice>("dark");
  const measured = useRef<Measured>({ boxes: {}, groups: {} });
  const lastEdit = useRef({ key: "", at: 0 });
  const root = useRef<HTMLDivElement>(null);
  const aspect = useMemo(screenAspect, []);
  const game = view.game;

  session.latest = draft;

  useLayoutEffect(() => {
    if (root.current) ensureFonts(root.current.ownerDocument);
  }, []);

  useEffect(() => {
    if (draft === session.original) return undefined;
    markDirty();
    const timer = window.setTimeout(() => {
      const current = runtime.snapshot().state?.settings;
      if (current) void runtime.save(withDraft(current, draft, false));
    }, SAVE_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [draft, markDirty, runtime, session.original]);

  const sample = useMemo(() => createSampleSource(capabilities), [capabilities]);
  const source = useMemo<LiveSource>(() => (game ? { latest: () => runtime.stream.latest() ?? sample.latest(), subscribe: (listener) => runtime.stream.subscribe(listener) } : sample), [game, runtime, sample]);

  const liveAppid = game?.liveAppid ?? null;
  const metricsKey = metricsOf(layout).join(",");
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
  const tx = useMemo(() => ({
    begin: () => history.begin(),
    replace: (next: HudLayout) => history.replace((current) => ({ ...current, layout: next })),
    commit: () => history.commit(),
  // history's functions are stable; the object is not.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }), [history.begin, history.replace, history.commit]);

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
    if (action?.type === "grab") history.begin();
    if (action?.type === "move") history.replace((current) => ({ ...current, layout: movePiece(current.layout, action.id, action.dx, action.dy) }));
    if (action?.type === "drop") history.commit();
    if (step.consumed && pad) {
      pad.preventDefault();
      pad.stopPropagation();
    }
    return step.consumed;
  };

  const add = (spec: PieceSpec) => {
    const result = addPiece(layout, spec, selected ?? undefined);
    if (!result.id) return;
    change(result.layout);
    setSelected(result.id);
    setTab("piece");
  };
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

  const shortcuts = {
    button: useLive((event: PadEvent) => {
      const command = padCommand(event.detail.button);
      if (!command) return;
      event.preventDefault();
      event.stopPropagation();
      releaseGrab();
      if (command === "undo") history.undo();
      else if (command === "redo") history.redo();
      else stepPiece(command === "next" ? 1 : -1);
    }),
    duplicate: useLive(() => { releaseGrab(); duplicate(); }),
    size: useLive(() => { releaseGrab(); quickSize(); }),
    use: useLive(use),
  };

  const shown = useMemo<HudLayout>(() => (layout.pieces.some((piece) => piece.hidden)
    ? { ...layout, pieces: layout.pieces.map((piece) => (piece.hidden ? { ...piece, hidden: false, style: { ...piece.style, opacity: piece.style.opacity * 0.25 } } : piece)) }
    : layout), [layout]);

  const art = liveAppid !== null ? gameHero(liveAppid)?.url : undefined;
  const background = scene === "game" && art ? `center / cover no-repeat url("${art}"), ${SCENES.dark}` : SCENES[scene === "bright" ? "bright" : "dark"];
  const full = layout.pieces.length >= MAX_PIECES;
  const current = layout.pieces.find((piece) => piece.id === selected);

  const hints: PadHint[] = [
    { glyph: "A", label: t(`hud2.editor.legend.${PAD_CONTEXT(mode)}`) },
    ...(mode !== "idle" ? [{ glyph: "✚", label: t(mode === "grab" ? "hud2.editor.legend.move" : "hud2.editor.legend.navigate") }] : []),
    { glyph: "L1 R1", label: t("hud2.editor.legend.cycle") },
    { glyph: "L2 R2", label: t("hud2.editor.legend.undoRedo") },
    { glyph: "X", label: t("hud2.editor.legend.duplicate") },
    { glyph: "Y", label: t("hud2.editor.legend.size") },
    { glyph: "≡", label: t("hud2.editor.legend.use") },
    { glyph: "B", label: t("hud2.editor.legend.back") },
  ];

  const stage = (pitch: number) => {
    const width = Math.round(aspect * 100) * pitch;
    const height = 100 * pitch;
    if (sheet === "start") {
      return <StartSheet width={width} height={height} aspect={aspect} capabilities={capabilities}
        onPick={(id: GalleryId | null) => {
          if (id) { change(replaceWithTemplate(layout, id)); setSelected(null); setPadMode("idle"); }
          setTab(id ? "design" : "add");
          setSheet(null);
        }} />;
    }
    if (sheet === "import") {
      return <ImportSheet width={width} height={height} aspect={aspect} capabilities={capabilities} onBack={() => setSheet(null)}
        onApply={(imported) => {
          const { flow: _flow, gap: _gap, ...rest } = layout;
          change({ ...rest, mode: imported.mode, pieces: imported.pieces, ...(imported.flow ? { flow: imported.flow } : {}), ...(imported.gap !== undefined ? { gap: imported.gap } : {}) });
          setSelected(null);
          setPadMode("idle");
          setSheet(null);
        }} />;
    }
    return (
      <Stage
        layout={layout} shown={shown} selected={selected} mode={mode} source={source} locale={lang} width={width} height={height}
        background={background} badge={t(game ? "hud2.editor.stage.live" : "hud2.editor.stage.sample")} emptyText={t("hud2.editor.stage.empty")}
        labels={{ resize: t("hud2.editor.resize"), before: t("hud2.editor.reorder.before"), after: t("hud2.editor.reorder.after"), ok: t(`hud2.editor.legend.${PAD_CONTEXT(mode)}`), cancel: t("hud2.editor.legend.drop") }}
        tx={tx} onSelect={select} onPad={canvasPad}
        onPadBlur={() => { releaseGrab(); setPadMode("idle"); }}
        onReorder={(delta) => { if (selected) change(moveLayer(layout, selected, delta)); }}
        onMeasured={(next) => { measured.current = next; }}
      />
    );
  };

  const toolbar = (
    <Focusable flow-children="row" style={{ display: "flex", alignItems: "center", gap: theme.space.xs }}>
      <IconButton label={t("hud2.editor.undo")} onPress={() => { releaseGrab(); history.undo(); }} disabled={!history.canUndo}><LuUndo2 /></IconButton>
      <IconButton label={t("hud2.editor.redo")} onPress={() => { releaseGrab(); history.redo(); }} disabled={!history.canRedo}><LuRedo2 /></IconButton>
      <IconButton label={t("hud2.editor.duplicate")} onPress={duplicate} disabled={!current || full}><LuCopy /></IconButton>
      <IconButton label={t("hud2.editor.remove")} onPress={() => { if (current) remove(current.id); }} disabled={!current}><LuTrash2 /></IconButton>
      <span style={{ flex: 1, minWidth: 0, textAlign: "right", fontSize: theme.font.caption, color: theme.color.textMuted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
        {current ? pieceName(current, t) : ""}
      </span>
    </Focusable>
  );

  const inspector = (
    <>
      <Segmented<Tab> value={tab} onChange={setTab}
        options={(["piece", "add", "layers", "design"] as const).map((id) => ({ value: id, label: t(`hud2.editor.tab.${id}`) }))} />
      {tab === "piece" && <PieceTab layout={layout} selected={selected} capabilities={capabilities} locale={lang} onChange={change} />}
      {tab === "add" && <AddTab capabilities={capabilities} full={full} onAdd={(metric) => add({ kind: "metric", metric, shape: undefined })} onText={() => add({ kind: "text", text: t("hud2.editor.add.textDefault") })} />}
      {tab === "layers" && (
        <LayersTab layout={layout} selected={selected} onSelect={(id) => { setSelected(id); setPadMode("idle"); }}
          onHide={(id, hidden) => change(setHidden(layout, id, hidden))} onMove={(id, delta) => change(moveLayer(layout, id, delta))} onRemove={remove} />
      )}
      {tab === "design" && (
        <DesignTab
          layout={layout} rateHz={draft.rateHz} scene={scene} gameArt={!!art}
          onName={(name) => change({ ...layout, name }, "name")}
          onMode={(next) => change(setMode(layout, next, measuredAnchors(layout, measured.current)))}
          onTemplate={(id) => change(applyTemplateStyle(layout, id))}
          onScale={(factor) => change(scaleSizes(layout, factor), "scale")}
          onRate={(rateHz) => history.push((currentDraft) => ({ ...currentDraft, rateHz }))}
          onScene={setScene}
          onRestart={() => setSheet("start")}
          onImport={() => setSheet("import")}
        />
      )}
    </>
  );

  return (
    <Focusable
      ref={root as never}
      flow-children="column"
      onButtonDown={shortcuts.button as never}
      onSecondaryButton={shortcuts.duplicate as never}
      onSecondaryActionDescription={t("hud2.editor.legend.duplicate")}
      onOptionsButton={shortcuts.size as never}
      onOptionsActionDescription={t("hud2.editor.legend.size")}
      onMenuButton={shortcuts.use as never}
      onMenuActionDescription={t("hud2.editor.use")}
      style={{ display: "block" }}
    >
      <EditorShell
        icon={<LuSave />}
        title={t("hud2.editor.title")}
        subtitle={layout.name}
        fit={{ width: Math.round(aspect * 100), height: 100, min: 1, max: 30, initial: 5 }}
        stage={stage}
        stageFooter={toolbar}
        inspector={inspector}
        legend={<PadLegend items={hints} />}
        backLabel={t("hud2.editor.back")}
        primaryLabel={t("hud2.editor.use")}
        primaryIcon={<LuSave />}
        onPrimary={use}
        onClose={leave}
      />
    </Focusable>
  );
};
