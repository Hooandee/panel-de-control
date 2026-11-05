import { Focusable, TextField } from "@decky/ui";
import { FC } from "react";

import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { defaultColorRule } from "../../core/colorRules";
import { duplicatePiece, removePiece, reorder, setAnchor, setShape, setStyle, setText } from "../../core/editor";
import { METRICS, SHAPES, type Anchor, type FontId, type HudLayout, type PieceStyle, type Shape } from "../../core/types";
import { FONT_FAMILY } from "../fonts";
import { Chip, Field, Segmented, Stepper, Swatches } from "./controls";

const COLORS = ["#ffffff", "#7dd3fc", "#22d3ee", "#a3e635", "#4ade80", "#fbbf24", "#f87171", "#ff4fd8", "#a78bfa", "#fffb7a"];
const FONTS: FontId[] = ["inter", "space", "orbitron", "pixel", "mono"];
const ANCHORS: Anchor[] = ["tl", "tc", "tr", "bl", "bc", "br"];
const ANCHOR_ICON: Record<Anchor, string> = { tl: "↖", tc: "↑", tr: "↗", bl: "↙", bc: "↓", br: "↘" };
const GLASS = "#ffffff26";
const DARK = "#000000a0";
const BORDER = "#ffffff47";
const SIZE_STEP = 0.2;
const RADIUS_STEP = 4;
const OPACITY_STEP = 0.1;

const round = (value: number, digits = 1) => Math.round(value * 10 ** digits) / 10 ** digits;
const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));

export const Inspector: FC<{
  layout: HudLayout;
  selected: string | null;
  onChange: (layout: HudLayout) => void;
  onSelect: (id: string | null) => void;
}> = ({ layout, selected, onChange, onSelect }) => {
  const { t } = useI18n();
  const piece = layout.pieces.find((candidate) => candidate.id === selected);
  if (!piece) return <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted, padding: 8 }}>{t("hud2.editor.select")}</div>;
  const style = piece.style;
  const patch = (next: Partial<PieceStyle>) => onChange(setStyle(layout, piece.id, next));
  const shapes: readonly Shape[] = piece.kind === "metric" ? SHAPES : ["text", "pill"];

  return (
    <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div style={{ fontWeight: 700 }}>{piece.metric && METRICS.includes(piece.metric) ? t(`hud2.metric.${piece.metric}`) : piece.text}</div>
      {piece.kind === "text" && (
        <TextField label={t("hud2.editor.text")} value={piece.text ?? ""} onChange={(event) => onChange(setText(layout, piece.id, event.target.value))} />
      )}
      <Field label={t("hud2.editor.shape")}>
        <Segmented value={piece.shape} options={shapes.map((shape) => ({ id: shape, label: t(`hud2.editor.shape.${shape}`) }))} onChange={(shape) => onChange(setShape(layout, piece.id, shape))} />
      </Field>
      <Field label={t("hud2.editor.font")}>
        <Segmented value={style.font} options={FONTS.map((font) => ({ id: font, label: <span style={{ fontFamily: FONT_FAMILY[font] }}>Aa</span> }))} onChange={(font) => patch({ font })} />
      </Field>
      <Field label={t("hud2.editor.size")}>
        <Stepper value={`${round(style.size)}`} onMinus={() => patch({ size: round(clamp(style.size - SIZE_STEP, 1, 20)) })} onPlus={() => patch({ size: round(clamp(style.size + SIZE_STEP, 1, 20)) })} />
      </Field>
      <Field label={t("hud2.editor.color")}>
        <Swatches value={style.color} colors={COLORS.map((color) => ({ value: color, label: color }))} onChange={(color) => color && patch({ color, colorRule: undefined })} />
      </Field>
      {piece.metric && (
        <Field label={t("hud2.editor.colorRule")}>
          <Chip active={!!style.colorRule} onPress={() => patch({ colorRule: style.colorRule ? undefined : defaultColorRule(piece.metric!) })}>
            {style.colorRule ? "✓" : "—"}
          </Chip>
        </Field>
      )}
      <Field label={t("hud2.editor.background")}>
        <Swatches
          value={style.bg}
          colors={[
            { value: undefined, label: t("hud2.editor.bg.none"), preview: "repeating-linear-gradient(45deg,#444 0 4px,#222 4px 8px)" },
            { value: GLASS, label: t("hud2.editor.bg.glass") },
            { value: DARK, label: t("hud2.editor.bg.dark") },
          ]}
          onChange={(bg) => patch({ bg })}
        />
        <Chip active={!!style.border} onPress={() => patch({ border: style.border ? undefined : BORDER })}>{t("hud2.editor.border")}</Chip>
      </Field>
      <Field label={t("hud2.editor.radius")}>
        <Stepper value={`${style.radius}`} onMinus={() => patch({ radius: clamp(style.radius - RADIUS_STEP, 0, 100) })} onPlus={() => patch({ radius: clamp(style.radius + RADIUS_STEP, 0, 100) })} />
      </Field>
      <Field label={t("hud2.editor.opacity")}>
        <Stepper value={`${Math.round(style.opacity * 100)} %`} onMinus={() => patch({ opacity: round(clamp(style.opacity - OPACITY_STEP, 0.3, 1)) })} onPlus={() => patch({ opacity: round(clamp(style.opacity + OPACITY_STEP, 0.3, 1)) })} />
      </Field>
      <Field label={t("hud2.editor.shadow")}>
        <Segmented value={style.shadow} options={(["none", "soft", "glow"] as const).map((id) => ({ id, label: t(`hud2.editor.shadow.${id}`) }))} onChange={(shadow) => patch({ shadow })} />
      </Field>
      {piece.kind === "metric" && (
        <Field label={`${t("hud2.editor.label")} / ${t("hud2.editor.unit")}`}>
          <Chip active={style.label} onPress={() => patch({ label: !style.label })}>{t("hud2.editor.label")}</Chip>
          <Chip active={style.unit} onPress={() => patch({ unit: !style.unit })}>{t("hud2.editor.unit")}</Chip>
        </Field>
      )}
      <Field label={t("hud2.editor.anchor")}>
        <Segmented value={piece.anchor} options={ANCHORS.map((id) => ({ id, label: ANCHOR_ICON[id] }))} onChange={(anchor) => onChange(setAnchor(layout, piece.id, anchor))} />
      </Field>
      {layout.mode === "stack" && (
        <Field label={t("hud2.editor.order")}>
          <Chip onPress={() => onChange(reorder(layout, piece.id, -1))}>←</Chip>
          <Chip onPress={() => onChange(reorder(layout, piece.id, 1))}>→</Chip>
        </Field>
      )}
      <Focusable flow-children="row" style={{ display: "flex", gap: 6 }}>
        <Chip onPress={() => {
          const result = duplicatePiece(layout, piece.id);
          if (!result.id) return;
          onChange(result.layout);
          onSelect(result.id);
        }}>{t("hud2.editor.duplicate")}</Chip>
        <Chip onPress={() => {
          onChange(removePiece(layout, piece.id));
          onSelect(null);
        }}>{t("hud2.editor.remove")}</Chip>
      </Focusable>
    </Focusable>
  );
};
