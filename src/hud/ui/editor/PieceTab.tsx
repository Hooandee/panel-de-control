import { TextField } from "@decky/ui";
import { FC, useState } from "react";

import { LuChevronDown, LuChevronRight, LuCopy, LuEqual, LuRotateCcw, LuPalette, LuTrash2 } from "react-icons/lu";

import { Collapsible, ColorPicker, InspectorGroup, ListRow, MenuRow, RowList, Segmented, Stepper, Swatches, ToggleRow, type SwatchOption } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { METRIC_GROUPS, shapesFor } from "../../core/catalog";
import { ruleFor, ruleKind, type RuleKind } from "../../core/colorRules";
import { setAnchor, setLabel, setMetric, setScrim, setShape, setStyle, setText } from "../../core/editor";
import { groupKey } from "../../core/groups";
import { PALETTE, PLATES, TEMPLATE_PLATES, withAlpha } from "../../core/palettes";
import { defaultSize, matchSizes, resetSize, setSize } from "../../core/resize";
import { FONT_FAMILY, FONT_STYLE, FONT_WEIGHT } from "../fonts";
import { LEAD, ShapePreview } from "./tiles";
import type { Anchor, Capabilities, FontId, HudLayout, MetricId, PieceStyle } from "../../core/types";
import { METRIC_ICON } from "./metricIcons";
import { pieceName } from "./LayersTab";

const FONTS: { id: FontId; name: string }[] = [
  { id: "inter", name: "Inter" }, { id: "space", name: "Space Grotesk" }, { id: "orbitron", name: "Orbitron" }, { id: "pixel", name: "VT323" },
  { id: "mono", name: "JetBrains Mono" }, { id: "b612", name: "B612 Mono" }, { id: "barlow", name: "Barlow" }, { id: "michroma", name: "Michroma" },
  { id: "seg7", name: "DSEG7" }, { id: "dots", name: "Doto" }, { id: "silk", name: "Silkscreen" }, { id: "chakra", name: "Chakra Petch" },
  { id: "fredoka", name: "Fredoka" }, { id: "bodoni", name: "Bodoni Moda" }, { id: "poster", name: "Big Shoulders" }, { id: "stencil", name: "Saira Stencil" },
  { id: "nixie", name: "Nixie One" },
];
/** A font's own digits and letters, the way the HUD would draw a value in it. */
const FontSample: FC<{ font: FontId }> = ({ font }) => (
  <span aria-hidden data-pdc-own-font style={{ display: "flex", alignItems: "center", justifyContent: "center", width: LEAD.width, height: LEAD.height, fontFamily: FONT_FAMILY[font],
    fontWeight: FONT_WEIGHT[font], fontStyle: FONT_STYLE[font] ?? "normal", fontSize: theme.ev.plus(theme.ev.fontBody, 2), lineHeight: 1, whiteSpace: "nowrap" }}>60 Aa</span>
);

const ANCHORS: Anchor[] = ["tl", "tc", "tr", "bl", "bc", "br"];
const ANCHOR_GLYPH: Record<Anchor, string> = { tl: "↖", tc: "↑", tr: "↗", bl: "↙", bc: "↓", br: "↘" };
/** The templates' swatches without the near-whites they repeat: one white, the rest are tints of it. */
const channels = (hex: string): number[] | null => (/^#[0-9a-f]{6}/i.test(hex) ? [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) : null);
const COLORS: string[] = PALETTE.filter((hex, index) => {
  const rgb = channels(hex);
  const nearWhite = !!rgb && rgb.every((v) => v > 0xe0);
  return !nearWhite || PALETTE.findIndex((other) => channels(other)?.every((v) => v > 0xe0)) === index;
});
const isDark = (hex: string) => (channels(hex)?.reduce((sum, v) => sum + v, 0) ?? 255) < 3 * 0x50;
/** A slash over the swatch's background: "none". */
const NONE = `linear-gradient(135deg, transparent 44%, ${theme.color.danger} 44% 56%, transparent 56%), ${theme.ev.surfaceRaised}`;

export const PieceTab: FC<{
  layout: HudLayout;
  selected: string | null;
  capabilities: Capabilities;
  locale: string;
  onChange: (next: HudLayout, key?: string) => void;
  /** The design holds as many pieces as it can: no copy. */
  full: boolean;
  onDuplicate: () => void;
  onRemove: (id: string) => void;
}> = ({ layout, selected, capabilities, onChange, full, onDuplicate, onRemove }) => {
  const { t, lang } = useI18n();
  const [custom, setCustom] = useState(false);
  const piece = layout.pieces.find((candidate) => candidate.id === selected);
  if (!piece) return <div style={{ fontSize: theme.ev.fontBody, color: theme.ev.textMuted, lineHeight: 1.4 }}>{t("hud2.editor.stage.noPiece")}</div>;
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
  const decimal = (value: number) => value.toLocaleString(lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const edge = theme.ev.textMuted;
  const colorOption = (color: string): SwatchOption => ({ id: color, color, label: color, ...(isDark(color) ? { edge } : {}) });
  const colorSwatches = (value: string | undefined, onPick: (color: string | undefined) => void, none?: string) => (
    <Swatches
      columns={6} align
      value={value ?? (none ? "none" : null)}
      options={[...(none ? [{ id: "none", color: NONE, label: none }] : []), ...COLORS.map(colorOption)]}
      onChange={(pick) => onPick(pick === "none" ? undefined : pick)}
    />
  );
  const plateOptions: SwatchOption[] = [
    { id: "none", color: NONE, label: t("hud2.editor.plate.none") },
    { id: PLATES.glass, color: PLATES.glass, label: t("hud2.editor.plate.glass") },
    { id: PLATES.dark, color: PLATES.dark, label: t("hud2.editor.plate.dark") },
    ...TEMPLATE_PLATES.map((plate, index) => ({ id: plate, color: plate, label: t("hud2.editor.plate.template", { n: index + 1 }) })),
  ].map((option) => ({ ...option, edge }));
  const kind = ruleKind(style.colorRule);
  const first = layout.pieces.find((candidate) => groupKey(candidate) === groupKey(piece)) ?? piece;

  const sizeShared = layout.pieces.some((other) => other.id !== id && other.kind === piece.kind && other.shape === piece.shape && other.style.size !== style.size);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.lg }}>
      <div style={{ fontSize: theme.ev.fontTitle, fontWeight: 600, color: theme.ev.text, lineHeight: 1.2, overflowWrap: "anywhere" }}>{pieceName(piece, t)}</div>

      {metric ? (
        <RowList>
          <MenuRow<MetricId> label={t("hud2.editor.piece.what")} value={piece.metric as MetricId} onPick={(next) => onChange(setMetric(layout, id, next))}
            options={METRIC_GROUPS.flatMap((group) => group.metrics).map((option) => ({ value: option, label: t(`hud2.metric.${option}`),
              preview: <span aria-hidden style={{ display: "flex", fontSize: theme.ev.plus(theme.ev.fontBody, 2) }}>{METRIC_ICON[option]}</span>, disabled: capabilities[option] === false }))} />
        </RowList>
      ) : (
        <InspectorGroup label={t("hud2.editor.piece.text")}>
          <TextField aria-label={t("hud2.editor.piece.text")} value={piece.text ?? ""} onChange={(event) => onChange(setText(layout, id, event.target.value), `text:${id}`)} />
        </InspectorGroup>
      )}

      <RowList>
        <MenuRow label={t("hud2.editor.piece.shape")} value={piece.shape} onPick={(shape) => onChange(setShape(layout, id, shape))}
          options={shapesFor(piece).map((shape) => ({ value: shape, label: t(`hud2.editor.shape.${shape}`),
            preview: <ShapePreview piece={piece} shape={shape} capabilities={capabilities} locale={lang} width={88} height={44} /> }))} />
        <MenuRow<FontId> label={t("hud2.editor.piece.font")} value={style.font} onPick={(font) => patch({ font })}
          options={FONTS.map((font) => ({ value: font.id, label: font.name, preview: <FontSample font={font.id} /> }))} />
        {metric && (
          <MenuRow<RuleKind> label={t("hud2.editor.piece.colorRule")} value={kind} onPick={(next) => patch({ colorRule: ruleFor(next, piece.metric as MetricId) })}
            options={(["off", "performance", "heat"] as const).map((rule) => ({ value: rule, label: t(`hud2.editor.rule.${rule}`) }))} />
        )}
      </RowList>

      {stepper(t("hud2.editor.piece.size"), { value: style.size, min: 1, max: 20, step: 0.2, format: decimal, set: (value) => onChange(setSize(layout, id, value), `size:${id}`) })}
      {(sizeShared || style.size !== defaultSize(piece.shape)) && (
        <RowList>
          {sizeShared && <ListRow label={t("hud2.editor.piece.sizeAll")} leading={<LuEqual />} onPick={() => onChange(matchSizes(layout, id))} />}
          {style.size !== defaultSize(piece.shape) && <ListRow label={t("hud2.editor.piece.sizeReset")} leading={<LuRotateCcw />} onPick={() => onChange(resetSize(layout, id))} />}
        </RowList>
      )}

      <InspectorGroup label={t("hud2.editor.piece.color")}>
        {colorSwatches(kind === "off" ? style.color : undefined, (color) => color && patch({ color, colorRule: undefined }))}
        <ListRow expanded={custom} label={t("hud2.editor.piece.colorOther")} leading={<LuPalette />} trailing={custom ? <LuChevronDown /> : <LuChevronRight />} onPick={() => setCustom(!custom)} />
        {custom && (
          <div style={{ marginLeft: theme.space.md, paddingLeft: theme.space.md, boxShadow: `inset 2px 0 0 ${theme.ev.hairline}` }}>
            <ColorPicker value={style.color} onChange={(color) => patch({ color, colorRule: undefined }, "color")}
              labels={{ hue: t("hud2.editor.color.hue"), saturation: t("hud2.editor.color.saturation"), brightness: t("hud2.editor.color.brightness"), less, more }} />
          </div>
        )}
      </InspectorGroup>

      {metric && (
        <InspectorGroup label={t("hud2.editor.piece.labelGroup")}>
          <RowList>
            <ToggleRow checked={style.label} label={t("hud2.editor.piece.label")} onChange={(label) => patch({ label })} />
            <ToggleRow checked={style.unit} label={t("hud2.editor.piece.unit")} onChange={(unit) => patch({ unit })} />
          </RowList>
          {style.label && (
            <TextField aria-label={t("hud2.editor.piece.labelText")} value={piece.text ?? ""} onChange={(event) => onChange(setLabel(layout, id, event.target.value), `label:${id}`)} />
          )}
        </InspectorGroup>
      )}

      <InspectorGroup label={t("hud2.editor.piece.plate")}>
        <Swatches columns={6} align value={style.bg ?? "none"} options={plateOptions} onChange={(plate) => patch({ bg: plate === "none" ? undefined : plate })} />
        <ToggleRow checked={!!style.border} label={t("hud2.editor.piece.border")} onChange={(on) => patch({ border: on ? withAlpha(style.color, 0.35) : undefined })} />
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
          <InspectorGroup label={t("hud2.editor.adv.tag")}>{colorSwatches(style.tag, (tag) => patch({ tag }), t("hud2.editor.adv.tagNone"))}</InspectorGroup>
          <InspectorGroup label={t("hud2.editor.adv.accent")}>{colorSwatches(style.accent, (accent) => patch({ accent }), t("hud2.editor.adv.accentAuto"))}</InspectorGroup>
          <RowList>
            <ToggleRow checked={!!style.lower} label={t("hud2.editor.adv.lower")} onChange={(lower) => patch({ lower: lower || undefined })} />
            {piece.shape === "graph" && <ToggleRow checked={style.grid === "graticule"} label={t("hud2.editor.adv.grid")} onChange={(on) => patch({ grid: on ? "graticule" : undefined })} />}
          </RowList>
          {layout.mode === "stack" && (
            <>
              <ToggleRow checked={!!first.style.scrim} label={t("hud2.editor.adv.scrim")} onChange={(on) => onChange(setScrim(layout, id, on))} />
              <InspectorGroup label={t("hud2.editor.adv.flow")}>
                <Segmented value={layout.flow ?? "row"} onChange={(flow) => onChange(flow === "column" ? { ...layout, flow } : (({ flow: _flow, ...rest }) => rest)(layout))}
                  options={(["row", "column"] as const).map((flow) => ({ value: flow, label: t(`hud2.editor.flow.${flow}`) }))} />
              </InspectorGroup>
              {stepper(t("hud2.editor.adv.gap"), { value: layout.gap ?? 0.8, min: 0, max: 10, step: 0.2, format: decimal, set: (gap) => onChange({ ...layout, gap }, "gap") })}
            </>
          )}
          <InspectorGroup label={t("hud2.editor.adv.anchor")}>
            <Segmented value={piece.anchor} onChange={(anchor) => onChange(setAnchor(layout, id, anchor))}
              options={ANCHORS.map((anchor) => ({ value: anchor, label: ANCHOR_GLYPH[anchor], ariaLabel: t(`hud2.editor.anchor.${anchor}`) }))} />
          </InspectorGroup>
        </div>
      </Collapsible>

      <RowList>
        <ListRow label={t("hud2.editor.duplicate")} leading={<LuCopy />} reason={full ? t("hud2.editor.add.full") : undefined} onPick={onDuplicate} />
        <ListRow label={t("hud2.editor.remove")} leading={<LuTrash2 />} onPick={() => onRemove(id)} />
      </RowList>
    </div>
  );
};
