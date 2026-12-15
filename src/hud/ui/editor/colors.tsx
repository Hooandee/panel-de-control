import { FC, useState } from "react";
import { LuChevronDown, LuChevronRight, LuPalette } from "react-icons/lu";

import { ColorPicker, InspectorGroup, ListRow, Swatches, type SwatchOption } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { theme } from "../../../theme";
import { PALETTE } from "../../core/palettes";

const channels = (hex: string): number[] | null => (/^#[0-9a-f]{6}/i.test(hex) ? [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) : null);
/** The templates' swatches without the near-whites they repeat: one white, the rest are tints of it. */
export const COLORS: string[] = PALETTE.filter((hex, index) => {
  const rgb = channels(hex);
  const nearWhite = !!rgb && rgb.every((v) => v > 0xe0);
  return !nearWhite || PALETTE.findIndex((other) => channels(other)?.every((v) => v > 0xe0)) === index;
});
const isDark = (hex: string) => (channels(hex)?.reduce((sum, v) => sum + v, 0) ?? 255) < 3 * 0x50;
/** A slash over the swatch's background: "none". */
export const NONE = `linear-gradient(135deg, transparent 44%, ${theme.color.danger} 44% 56%, transparent 56%), ${theme.ev.surfaceRaised}`;

const colorOption = (color: string): SwatchOption => ({ id: color, color, label: color, ...(isDark(color) ? { edge: theme.ev.textMuted } : {}) });

/** The palette as swatches; with `none`, a first swatch that clears the color. */
export const ColorSwatches: FC<{ value: string | undefined; onPick: (color: string | undefined) => void; none?: string }> = ({ value, onPick, none }) => (
  <Swatches
    columns={6} align
    value={value ?? (none ? "none" : null)}
    options={[...(none ? [{ id: "none", color: NONE, label: none }] : []), ...COLORS.map(colorOption)]}
    onChange={(pick) => onPick(pick === "none" ? undefined : pick)}
  />
);

/** A labelled color choice: the palette, and «Otro color» unfolding a free picker. */
export const ColorChoice: FC<{ label: string; value: string | undefined; picked?: string; onPick: (color: string) => void; onSlide: (color: string) => void }> = ({ label, value, picked, onPick, onSlide }) => {
  const { t } = useI18n();
  const [custom, setCustom] = useState(false);
  return (
    <InspectorGroup label={label}>
      <ColorSwatches value={picked} onPick={(color) => color && onPick(color)} />
      <ListRow expanded={custom} label={t("hud2.editor.piece.colorOther")} leading={<LuPalette />} trailing={custom ? <LuChevronDown /> : <LuChevronRight />} onPick={() => setCustom(!custom)} />
      {custom && value && (
        <div style={{ marginLeft: theme.space.md, paddingLeft: theme.space.md, boxShadow: `inset 2px 0 0 ${theme.ev.hairline}` }}>
          <ColorPicker value={value} onChange={onSlide}
            labels={{ hue: t("hud2.editor.color.hue"), saturation: t("hud2.editor.color.saturation"), brightness: t("hud2.editor.color.brightness"), less: t("hud2.editor.piece.less"), more: t("hud2.editor.piece.more") }} />
        </div>
      )}
    </InspectorGroup>
  );
};
