import { FC } from "react";
import { LuLayoutTemplate, LuPalette } from "react-icons/lu";

import { ChoiceRows, InspectorGroup, ListRow, MenuRow, RowList, Stepper } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { GALLERY_IDS } from "../../core/gallery";
import { DEFAULT_GAP } from "../../core/limits";
import { applyTemplateStyle } from "../../core/restyle";
import type { Capabilities, HudLayout } from "../../core/types";
import { TemplateThumb } from "../TemplateThumb";
import { BgThumb, bgName } from "./BackgroundSheet";
import type { Resolved } from "./previewBackground";
import { Lead } from "./tiles";

/** The mean piece size, so «Tamaño general» reads as one number for the whole design. */
export const meanSize = (layout: HudLayout) => (layout.pieces.length ? layout.pieces.reduce((sum, piece) => sum + piece.style.size, 0) / layout.pieces.length : 1);

const STYLE_PREVIEW = { width: 120, height: 64 };

export const DesignTab: FC<{
  layout: HudLayout;
  capabilities: Capabilities;
  rateHz: number;
  background: Resolved;
  /** The mean size when the editor opened: «Tamaño general» shows the design against it, 100 % at the start. */
  scaleBase: number;
  onMode: (mode: HudLayout["mode"]) => void;
  onTemplate: (id: (typeof GALLERY_IDS)[number]) => void;
  onScale: (factor: number) => void;
  onGap: (gap: number) => void;
  onRate: (rateHz: number) => void;
  onPickBackground: () => void;
  onRestart: () => void;
}> = ({ layout, capabilities, rateHz, background, scaleBase, onMode, onTemplate, onScale, onGap, onRate, onPickBackground, onRestart }) => {
  const { t, lang } = useI18n();
  const scale = Math.round((meanSize(layout) / scaleBase) * 10) * 10;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.lg }}>
      <InspectorGroup label={t("hud2.editor.design.mode")}>
        <ChoiceRows<HudLayout["mode"]> value={layout.mode} onChange={onMode} options={[{ value: "stack", label: t("hud2.editor.mode.stack") }, { value: "free", label: t("hud2.editor.mode.free") }]} />
      </InspectorGroup>

      <RowList>
        <MenuRow label={t("hud2.editor.design.restyle")} note={t("hud2.editor.design.restyleNote")} leading={<Lead><LuPalette /></Lead>} onPick={onTemplate}
          options={GALLERY_IDS.map((id) => ({ value: id, label: t(`hud2.design.${id}`),
            preview: <TemplateThumb layout={applyTemplateStyle(layout, id)} width={STYLE_PREVIEW.width} height={STYLE_PREVIEW.height} capabilities={capabilities} locale={lang} padding={2} maxScale={6} boost={3} /> }))} />
        <ListRow label={t("hud2.editor.design.restart")} note={t("hud2.editor.design.restartNote")} leading={<Lead><LuLayoutTemplate /></Lead>} onPick={onRestart} />
      </RowList>

      <InspectorGroup label={t("hud2.editor.design.scale")}>
        <Stepper value={scale} min={50} max={200} step={10} label={t("hud2.editor.design.scale")} format={(value) => (value / 100).toLocaleString(lang, { style: "percent" })}
          decrementLabel={t("hud2.editor.design.scaleLess")} incrementLabel={t("hud2.editor.design.scaleMore")} onChange={(value) => onScale(value / scale)} />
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

      <InspectorGroup label={t("hud2.editor.scene.label")}>
        <RowList>
          <ListRow label={bgName(background, t)} note={t("hud2.editor.bg.pick")} leading={<BgThumb source={background} width={44} height={26} />} onPick={onPickBackground} />
        </RowList>
      </InspectorGroup>

    </div>
  );
};
