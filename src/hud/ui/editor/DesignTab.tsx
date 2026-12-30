import { FC, useRef } from "react";
import { LuShare2, LuLayoutTemplate, LuPalette, LuRotateCcw } from "react-icons/lu";

import { ChoiceRows, InspectorGroup, ListRow, MenuRow, RowList, Stepper } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { GALLERY_IDS } from "../../core/gallery";
import { DEFAULT_GAP } from "../../core/limits";
import { defaultSize } from "../../core/resize";
import { applyTemplateStyle } from "../../core/restyle";
import { accentOf } from "../../core/accent";
import type { Capabilities, HudLayout } from "../../core/types";
import { TemplateThumb } from "../TemplateThumb";
import { ColorChoice } from "./colors";

/** The mean piece size, so «Tamaño general» reads as one number for the whole design. */
export const meanSize = (layout: HudLayout) => (layout.pieces.length ? layout.pieces.reduce((sum, piece) => sum + piece.style.size, 0) / layout.pieces.length : 1);

const STYLE_PREVIEW = { width: 120, height: 64 };

export const DesignTab: FC<{
  layout: HudLayout;
  capabilities: Capabilities;
  rateHz: number;
  /** The mean size when the editor opened: «Tamaño general» shows the design against it, 100 % at the start. */
  scaleBase: number;
  onMode: (mode: HudLayout["mode"]) => void;
  onTemplate: (id: (typeof GALLERY_IDS)[number]) => void;
  onScale: (factor: number) => void;
  onResetSizes: () => void;
  /** Repaints the design's signature color; a slide merges into one undo step. */
  onAccent: (color: string, from: string, sliding: boolean) => void;
  onGap: (gap: number) => void;
  onRate: (rateHz: number) => void;
  onRestart: () => void;
  onShare: () => void;
}> = ({ layout, capabilities, rateHz, scaleBase, onMode, onTemplate, onScale, onResetSizes, onAccent, onGap, onRate, onRestart, onShare }) => {
  const { t, lang } = useI18n();
  const detected = accentOf(layout) ?? undefined;
  // What the picker last painted: while it slides, the design's own accent can read as another color.
  const painted = useRef<string | undefined>(undefined);
  const accent = painted.current && painted.current !== detected && layout.pieces.some((piece) => JSON.stringify(piece.style).includes(painted.current!)) ? painted.current : detected;
  const paint = (color: string, sliding: boolean) => { if (!accent) return; onAccent(color, accent, sliding); painted.current = color.slice(0, 7).toLowerCase(); };
  const scale = Math.round((meanSize(layout) / scaleBase) * 10) * 10;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.lg }}>
      <InspectorGroup label={t("hud2.editor.design.mode")}>
        <ChoiceRows<HudLayout["mode"]> value={layout.mode} onChange={onMode} options={[{ value: "stack", label: t("hud2.editor.mode.stack") }, { value: "free", label: t("hud2.editor.mode.free") }]} />
      </InspectorGroup>

      <RowList>
        <MenuRow label={t("hud2.editor.design.restyle")} note={t("hud2.editor.design.restyleNote")} leading={<LuPalette />} onPick={onTemplate}
          options={GALLERY_IDS.map((id) => ({ value: id, label: t(`hud2.design.${id}`),
            preview: <TemplateThumb layout={applyTemplateStyle(layout, id)} width={STYLE_PREVIEW.width} height={STYLE_PREVIEW.height} capabilities={capabilities} locale={lang} padding={2} maxScale={6} boost={3} /> }))} />
        <ListRow label={t("hud2.editor.design.restart")} note={t("hud2.editor.design.restartNote")} leading={<LuLayoutTemplate />} onPick={onRestart} />
        <ListRow label={t("hud2.editor.share.title")} leading={<LuShare2 />} onPick={onShare} />
      </RowList>

      {accent && <ColorChoice label={t("hud2.editor.design.accent")} value={accent} picked={accent} onPick={(color) => paint(color, false)} onSlide={(color) => paint(color, true)} />}

      <InspectorGroup label={t("hud2.editor.design.scale")}>
        <Stepper value={scale} min={50} max={200} step={10} label={t("hud2.editor.design.scale")} format={(value) => (value / 100).toLocaleString(lang, { style: "percent" })}
          decrementLabel={t("hud2.editor.design.scaleLess")} incrementLabel={t("hud2.editor.design.scaleMore")} onChange={(value) => onScale(value / scale)} />
        {layout.pieces.some((piece) => piece.style.size !== defaultSize(piece.shape)) && (
          <RowList><ListRow label={t("hud2.editor.design.sizeReset")} leading={<LuRotateCcw />} onPick={onResetSizes} /></RowList>
        )}
      </InspectorGroup>

      {layout.mode === "stack" && (
        <InspectorGroup label={t("hud2.editor.design.gap")}>
          <Stepper value={layout.gap ?? DEFAULT_GAP} min={0} max={4} step={0.2} label={t("hud2.editor.design.gap")}
            format={(value) => (value === 0 ? t("hud2.editor.design.gapNone") : value.toLocaleString(lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 }))}
            decrementLabel={`${t("hud2.editor.design.gap")}: ${t("hud2.editor.piece.less")}`} incrementLabel={`${t("hud2.editor.design.gap")}: ${t("hud2.editor.piece.more")}`} onChange={onGap} />
        </InspectorGroup>
      )}

      <InspectorGroup label={t("hud2.editor.design.rate")}>
        <Stepper value={rateHz} min={1} max={4} step={1} label={t("hud2.editor.design.rate")} format={(value) => t("hud2.editor.design.rateValue", { n: value })}
          decrementLabel={`${t("hud2.editor.design.rate")}: ${t("hud2.editor.piece.less")}`} incrementLabel={`${t("hud2.editor.design.rate")}: ${t("hud2.editor.piece.more")}`} onChange={onRate} />
      </InspectorGroup>

    </div>
  );
};
