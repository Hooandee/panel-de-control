import { TextField } from "@decky/ui";
import { FC, useState } from "react";

import { Chip, ChipRow, Collapsible, ColorPicker, InspectorGroup, Segmented, Stepper, Swatches, ToggleChip, type SwatchOption } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { shapesFor } from "../../core/catalog";
import { ruleFor, ruleKind, type RuleKind } from "../../core/colorRules";
import { setAnchor, setLabel, setMetric, setScrim, setShape, setStyle, setText } from "../../core/editor";
import { PALETTE, PLATES, TEMPLATE_PLATES, withAlpha } from "../../core/palettes";
import { setSize } from "../../core/resize";
import type { Anchor, Capabilities, FontId, HudLayout, MetricId, PieceStyle } from "../../core/types";
import { FONT_FAMILY } from "../fonts";
import { MetricPicker } from "./AddTab";
import { pieceName } from "./LayersTab";
import { ShapePreview, Tile, TileGrid } from "./tiles";

const FONTS: { id: FontId; name: string }[] = [
  { id: "inter", name: "Inter" }, { id: "space", name: "Space Grotesk" }, { id: "orbitron", name: "Orbitron" }, { id: "pixel", name: "VT323" },
  { id: "mono", name: "JetBrains Mono" }, { id: "b612", name: "B612 Mono" }, { id: "barlow", name: "Barlow" }, { id: "michroma", name: "Michroma" },
];
const ANCHORS: Anchor[] = ["tl", "tc", "tr", "bl", "bc", "br"];
const ANCHOR_GLYPH: Record<Anchor, string> = { tl: "↖", tc: "↑", tr: "↗", bl: "↙", bc: "↓", br: "↘" };
/** A slash over the swatch's background: "none". */
const NONE = `linear-gradient(135deg, transparent 44%, ${theme.color.danger} 44% 56%, transparent 56%), ${theme.color.surfaceRaised}`;

export const PieceTab: FC<{
  layout: HudLayout;
  selected: string | null;
  capabilities: Capabilities;
  locale: string;
  onChange: (next: HudLayout, key?: string) => void;
}> = ({ layout, selected, capabilities, locale, onChange }) => {
  const { t } = useI18n();
  const [custom, setCustom] = useState(false);
  const piece = layout.pieces.find((candidate) => candidate.id === selected);
  if (!piece) return <div style={{ fontSize: theme.font.body, color: theme.color.textMuted }}>{t("hud2.editor.stage.noPiece")}</div>;
  const { style } = piece;
  const id = piece.id;
  const metric = piece.kind === "metric";
  const patch = (next: Partial<PieceStyle>, key?: string) => onChange(setStyle(layout, id, next), key && `${key}:${id}`);
  const less = t("hud2.editor.piece.less");
  const more = t("hud2.editor.piece.more");
  const stepper = (label: string, props: { value: number; min: number; max: number; step: number; format?: (value: number) => string; set: (value: number) => void }) => (
    <InspectorGroup label={label}>
      <Stepper value={props.value} min={props.min} max={props.max} step={props.step} format={props.format} label={label}
        decrementLabel={`${label}: ${less}`} incrementLabel={`${label}: ${more}`} onChange={props.set} />
    </InspectorGroup>
  );
  const colorOption = (color: string): SwatchOption => ({ id: color, color, label: color });
  const colorSwatches = (value: string | undefined, onPick: (color: string | undefined) => void, none?: string) => (
    <Swatches
      columns={6}
      value={value ?? (none ? "none" : null)}
      options={[...(none ? [{ id: "none", color: NONE, label: none }] : []), ...PALETTE.map(colorOption)]}
      onChange={(pick) => onPick(pick === "none" ? undefined : pick)}
    />
  );
  const plateOptions: SwatchOption[] = [
    { id: "none", color: NONE, label: t("hud2.editor.plate.none") },
    { id: PLATES.glass, color: PLATES.glass, label: t("hud2.editor.plate.glass") },
    { id: PLATES.dark, color: PLATES.dark, label: t("hud2.editor.plate.dark") },
    ...TEMPLATE_PLATES.map((plate, index) => ({ id: plate, color: plate, label: t("hud2.editor.plate.template", { n: index + 1 }) })),
  ];
  const kind = ruleKind(style.colorRule);
  const first = layout.pieces.find((candidate) => (candidate.group ?? `anchor:${candidate.anchor}`) === (piece.group ?? `anchor:${piece.anchor}`)) ?? piece;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.lg }}>
      <div style={{ fontSize: theme.font.body, fontWeight: 800, color: theme.color.textPrimary, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{pieceName(piece, t)}</div>

      {metric ? (
        <Collapsible label={t("hud2.editor.piece.what")}>
          <MetricPicker capabilities={capabilities} current={piece.metric as MetricId} onPick={(next) => onChange(setMetric(layout, id, next))} />
        </Collapsible>
      ) : (
        <InspectorGroup label={t("hud2.editor.piece.text")}>
          <TextField value={piece.text ?? ""} onChange={(event) => onChange(setText(layout, id, event.target.value), `text:${id}`)} />
        </InspectorGroup>
      )}

      <InspectorGroup label={t("hud2.editor.piece.shape")}>
        <TileGrid columns={3}>
          {shapesFor(piece).map((shape) => (
            <Tile key={shape} label={t(`hud2.editor.shape.${shape}`)} active={piece.shape === shape} onPick={() => onChange(setShape(layout, id, shape))}>
              <ShapePreview piece={piece} shape={shape} capabilities={capabilities} locale={locale} />
            </Tile>
          ))}
        </TileGrid>
      </InspectorGroup>

      {stepper(t("hud2.editor.piece.size"), { value: style.size, min: 1, max: 20, step: 0.2, format: (value) => value.toFixed(1), set: (value) => onChange(setSize(layout, id, value), `size:${id}`) })}

      <InspectorGroup label={t("hud2.editor.piece.color")}>
        {colorSwatches(kind === "off" ? style.color : undefined, (color) => color && patch({ color, colorRule: undefined }))}
        <Chip active={custom} pressed={custom} label={t("hud2.editor.piece.colorOther")} onPick={() => setCustom(!custom)} />
        {custom && (
          <ColorPicker value={style.color} onChange={(color) => patch({ color, colorRule: undefined }, "color")}
            labels={{ hue: t("hud2.editor.color.hue"), saturation: t("hud2.editor.color.saturation"), brightness: t("hud2.editor.color.brightness"), less, more }} />
        )}
      </InspectorGroup>

      {metric && (
        <InspectorGroup label={t("hud2.editor.piece.colorRule")}>
          <Segmented<RuleKind> value={kind} onChange={(next) => patch({ colorRule: ruleFor(next, piece.metric as MetricId) })}
            options={(["off", "performance", "heat"] as const).map((rule) => ({ value: rule, label: t(`hud2.editor.rule.${rule}`) }))} />
        </InspectorGroup>
      )}

      {metric && (
        <InspectorGroup label={t("hud2.editor.piece.label")}>
          <ChipRow>
            <ToggleChip checked={style.label} label={t("hud2.editor.piece.label")} onChange={(label) => patch({ label })} />
            <ToggleChip checked={style.unit} label={t("hud2.editor.piece.unit")} onChange={(unit) => patch({ unit })} />
          </ChipRow>
          {style.label && (
            <TextField value={piece.text ?? ""} onChange={(event) => onChange(setLabel(layout, id, event.target.value), `label:${id}`)} />
          )}
        </InspectorGroup>
      )}

      <InspectorGroup label={t("hud2.editor.piece.font")}>
        <TileGrid columns={4}>
          {FONTS.map((font) => (
            <Tile key={font.id} label={font.name} active={style.font === font.id} onPick={() => patch({ font: font.id })}>
              <span style={{ fontFamily: FONT_FAMILY[font.id], fontSize: 17, lineHeight: 1 }}>Aa</span>
            </Tile>
          ))}
        </TileGrid>
      </InspectorGroup>

      <InspectorGroup label={t("hud2.editor.piece.plate")}>
        <Swatches columns={6} value={style.bg ?? "none"} options={plateOptions} onChange={(plate) => patch({ bg: plate === "none" ? undefined : plate })} />
        <ChipRow>
          <ToggleChip checked={!!style.border} label={t("hud2.editor.piece.border")} onChange={(on) => patch({ border: on ? withAlpha(style.color, 0.35) : undefined })} />
        </ChipRow>
      </InspectorGroup>

      {stepper(t("hud2.editor.piece.radius"), { value: style.radius, min: 0, max: 100, step: 4, set: (radius) => patch({ radius }, "radius") })}
      {stepper(t("hud2.editor.piece.opacity"), { value: Math.round(style.opacity * 100), min: 30, max: 100, step: 10, format: (value) => `${value} %`, set: (value) => patch({ opacity: value / 100 }, "opacity") })}

      <InspectorGroup label={t("hud2.editor.piece.shadow")}>
        <Segmented value={style.shadow} onChange={(shadow) => patch({ shadow })}
          options={(["none", "soft", "glow"] as const).map((shadow) => ({ value: shadow, label: t(`hud2.editor.shadow.${shadow}`) }))} />
      </InspectorGroup>

      <Collapsible label={t("hud2.editor.piece.advanced")}>
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.lg }}>
          {stepper(t("hud2.editor.adv.skew"), { value: style.skew ?? 0, min: -30, max: 30, step: 2, format: (value) => `${value}°`, set: (skew) => patch({ skew: skew || undefined }, "skew") })}
          <InspectorGroup label={t("hud2.editor.adv.tag")}>{colorSwatches(style.tag, (tag) => patch({ tag }), t("hud2.editor.plate.none"))}</InspectorGroup>
          <InspectorGroup label={t("hud2.editor.adv.accent")}>{colorSwatches(style.accent, (accent) => patch({ accent }), t("hud2.editor.plate.none"))}</InspectorGroup>
          <ChipRow>
            <ToggleChip checked={!!style.lower} label={t("hud2.editor.adv.lower")} onChange={(lower) => patch({ lower: lower || undefined })} />
            {piece.shape === "graph" && <ToggleChip checked={style.grid === "graticule"} label={t("hud2.editor.adv.grid")} onChange={(on) => patch({ grid: on ? "graticule" : undefined })} />}
          </ChipRow>
          {layout.mode === "stack" && (
            <>
              <ChipRow>
                <ToggleChip checked={!!first.style.scrim} label={t("hud2.editor.adv.scrim")} onChange={(on) => onChange(setScrim(layout, id, on))} />
              </ChipRow>
              <InspectorGroup label={t("hud2.editor.adv.flow")}>
                <Segmented value={layout.flow ?? "row"} onChange={(flow) => onChange(flow === "column" ? { ...layout, flow } : (({ flow: _flow, ...rest }) => rest)(layout))}
                  options={(["row", "column"] as const).map((flow) => ({ value: flow, label: t(`hud2.editor.flow.${flow}`) }))} />
              </InspectorGroup>
              {stepper(t("hud2.editor.adv.gap"), { value: layout.gap ?? 0.8, min: 0, max: 10, step: 0.2, format: (value) => value.toFixed(1), set: (gap) => onChange({ ...layout, gap }, "gap") })}
            </>
          )}
          <InspectorGroup label={t("hud2.editor.adv.anchor")}>
            <Segmented value={piece.anchor} onChange={(anchor) => onChange(setAnchor(layout, id, anchor))}
              options={ANCHORS.map((anchor) => ({ value: anchor, label: ANCHOR_GLYPH[anchor], ariaLabel: anchor }))} />
          </InspectorGroup>
        </div>
      </Collapsible>
    </div>
  );
};
