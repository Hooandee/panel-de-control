import { Focusable, TextField } from "@decky/ui";
import { FC, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { MAX_PIECES, addPiece, setMode, type PieceSpec } from "../../core/editor";
import { sampleSnapshot } from "../../core/sample";
import { METRICS, type HudLayout, type HudSnapshot, type MetricId, type Shape } from "../../core/types";
import type { HudRuntime } from "../../steam/runtime";
import { ensureFonts } from "../fonts";
import type { LiveSource } from "../pieces";
import { useHudView } from "../useHudRuntime";
import { Chip, Segmented } from "./controls";
import { EditorCanvas, measuredAnchors } from "./EditorCanvas";
import { Inspector } from "./Inspector";

const SAVE_DELAY_MS = 600;

const FIRST_SHAPE: Partial<Record<MetricId, Shape>> = {
  fps: "pill", frametime: "graph", cpu_temp: "ring", gpu_temp: "ring", cpu_load: "bar", gpu_load: "bar", battery: "ring",
};

/** Full-screen page where a design of one's own is built; every change shows at once and saves shortly after. */
export const HudEditor: FC<{ runtime: HudRuntime; layoutId: string; onClose?: () => void }> = ({ runtime, layoutId, onClose }) => {
  const { t, lang } = useI18n();
  const view = useHudView(runtime);
  const settings = view.state?.settings;
  const capabilities = view.state?.capabilities ?? {};
  const [layout, setLayout] = useState<HudLayout | null>(() => settings?.layouts[layoutId] ?? null);
  const [selected, setSelected] = useState<string | null>(null);
  const measured = useRef<Parameters<typeof measuredAnchors>[1]>({ boxes: {}, groups: {} });
  const pending = useRef<HudLayout | null>(null);
  const timer = useRef<number | null>(null);
  const root = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (root.current) ensureFonts(root.current.ownerDocument);
  }, []);

  const flush = useCallback(() => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = null;
    const next = pending.current;
    const current = runtime.snapshot().state?.settings;
    pending.current = null;
    if (next && current) void runtime.save({ ...current, layouts: { ...current.layouts, [next.id]: next } });
  }, [runtime]);

  useEffect(() => flush, [flush]);

  const change = useCallback((next: HudLayout) => {
    setLayout(next);
    pending.current = next;
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(flush, SAVE_DELAY_MS);
  }, [flush]);

  const source = useMemo<LiveSource>(() => {
    const sample: HudSnapshot = sampleSnapshot(capabilities);
    const live = view.game ? runtime.stream : null;
    return {
      latest: () => live?.latest() ?? sample,
      subscribe: (listener) => live?.subscribe(listener) ?? (() => undefined),
    };
  }, [capabilities, view.game, runtime]);

  const close = () => {
    flush();
    onClose?.();
  };

  if (!layout) return null;
  const full = layout.pieces.length >= MAX_PIECES;
  const add = (spec: PieceSpec) => {
    const result = addPiece(layout, spec);
    if (!result.id) return;
    change(result.layout);
    setSelected(result.id);
  };

  return (
    <Focusable
      onCancelButton={close as never}
      style={{ boxSizing: "border-box", height: "100%", padding: "48px 16px 52px", background: "#0d0f14", color: "#ffffff" }}
    >
      <div ref={root} style={{ display: "flex", flexDirection: "column", gap: 10, height: "100%", minHeight: 0 }}>
        <Focusable flow-children="row" style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <TextField label={t("hud2.editor.name")} value={layout.name} onChange={(event) => change({ ...layout, name: event.target.value.slice(0, 40) })} />
          </div>
          <Segmented
            value={layout.mode}
            options={[{ id: "stack", label: t("hud2.editor.stack") }, { id: "free", label: t("hud2.editor.free") }]}
            onChange={(mode) => change(setMode(layout, mode, measuredAnchors(layout, measured.current)))}
          />
          <Chip onPress={close}>{t("hud2.editor.close")}</Chip>
        </Focusable>
        <Focusable flow-children="row" style={{ display: "flex", gap: 10, minHeight: 0, flex: 1 }}>
          <Focusable flow-children="column" style={{ width: "clamp(130px, 19%, 190px)", flex: "0 0 auto", display: "flex", flexDirection: "column", gap: 4, overflowY: "auto" }}>
            <div style={{ fontSize: 11, textTransform: "uppercase", letterSpacing: "0.06em", color: theme.color.textMuted }}>{t("hud2.editor.add")}</div>
            {full && <div style={{ fontSize: theme.font.caption, color: theme.color.warn }}>{t("hud2.editor.full")}</div>}
            {METRICS.map((metric) => {
              const missing = capabilities[metric] === false;
              return (
                <Chip
                  key={metric}
                  disabled={full || missing}
                  label={missing ? `${t(`hud2.metric.${metric}`)}: ${t("hud2.editor.unavailable")}` : undefined}
                  onPress={() => add({ kind: "metric", metric, shape: FIRST_SHAPE[metric] })}
                  style={{ width: "100%", textAlign: "left" }}
                >
                  {t(`hud2.metric.${metric}`)}
                </Chip>
              );
            })}
            <Chip disabled={full} onPress={() => add({ kind: "text", text: t("hud2.editor.textDefault") })} style={{ width: "100%", textAlign: "left" }}>
              {t("hud2.editor.text")}
            </Chip>
          </Focusable>
          <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 6 }}>
            <EditorCanvas
              layout={layout}
              selected={selected}
              source={source}
              locale={lang}
              hint={(mode) => (layout.pieces.length ? t(`hud2.editor.hint.${mode}`) : t("hud2.editor.empty"))}
              onSelect={setSelected}
              onChange={change}
              onMeasured={(next) => { measured.current = next; }}
            />
          </div>
          <div style={{ width: "clamp(190px, 26%, 290px)", flex: "0 0 auto", overflowY: "auto" }}>
            <Inspector layout={layout} selected={selected} onChange={change} onSelect={setSelected} />
          </div>
        </Focusable>
      </div>
    </Focusable>
  );
};
