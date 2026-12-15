import { Focusable, NavEntryPositionPreferences } from "@decky/ui";
import { Children, FC, ReactNode, useRef, useState } from "react";

import { Chip, ChipRow, useLive } from "../components/editor";
import { useI18n } from "../i18n";
import { useRefocusWhenRemoved } from "../navigation/refocusWhenRemoved";
import { theme } from "../theme";

/** The lit dot beside the name of the page the plate is showing; it reads aloud as the badge does. */
const OnPanelDot: FC<{ label: string }> = ({ label }) => (
  <span role="img" aria-label={label}
    style={{ width: 7, height: 7, borderRadius: theme.shape.round, background: theme.color.ok, flex: "0 0 auto", boxShadow: `0 0 6px ${theme.color.ok}` }} />
);

const tileStyle = (focused: boolean, selected: boolean) => ({
  borderRadius: theme.shape.container,
  padding: theme.space.sm,
  display: "flex",
  flexDirection: "column" as const,
  alignItems: "center",
  gap: theme.space.xs + 2,
  minWidth: 0,
  background: selected ? `rgba(${theme.color.accentRgb},0.14)` : theme.color.surfaceRaised,
  boxShadow: focused
    ? `inset 0 0 0 2px ${theme.color.accent}, 0 0 0 2px ${theme.color.accent}, 0 6px 18px rgba(0,0,0,0.45)`
    : selected ? `inset 0 0 0 2px ${theme.color.accent}aa` : `inset 0 0 0 1px ${theme.color.outline}`,
  transform: focused ? "scale(1.04)" : "scale(1)",
  transition: "box-shadow 120ms ease, transform 120ms ease, background 160ms ease",
});


/**
 * The picture of a tile that does something instead of showing a page: draw, import, compose, new.
 * A plate whose pixels are square gives it a size; one whose page is wider than the tile gives it a
 * shape instead, and it takes the width of its cell.
 */
export const ActionArt: FC<{ icon: ReactNode; width?: number; height?: number; ratio?: string }> = ({ icon, width, height, ratio }) => (
  <div style={{ width: width ?? "100%", height, aspectRatio: height ? undefined : ratio, boxSizing: "border-box",
    borderRadius: theme.radius.sm - 2, display: "flex", alignItems: "center", justifyContent: "center",
    background: `radial-gradient(circle at 50% 40%, rgba(${theme.color.accentRgb},0.25), ${theme.accessory.actionArt} 70%)`, color: theme.color.accent }}>
    {icon}
  </div>
);

const CATEGORIES_PER_ROW = 3;
const chunk = <T,>(list: readonly T[], size: number): T[][] =>
  Array.from({ length: Math.ceil(list.length / size) }, (_, i) => list.slice(i * size, i * size + size));

/**
 * The gallery of a faceplate: its kinds of page across the top and the chosen kind underneath.
 * Equal rows of three, because a scrolling strip hid the last kinds at the menu's edge.
 */
export const AccessoryGallery: FC<{
  categories: readonly { id: string; label: string }[];
  active: string;
  onPick: (id: string) => void;
  children: ReactNode;
}> = ({ categories, active, onPick, children }) => (
  <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
    <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
      {chunk(categories, CATEGORIES_PER_ROW).map((row) => (
        <ChipRow key={row[0].id}>
          {row.map((category) => (
            <Chip key={category.id} label={category.label} active={category.id === active} onPick={() => onPick(category.id)} />
          ))}
          {row.length < CATEGORIES_PER_ROW && <div style={{ flex: CATEGORIES_PER_ROW - row.length }} />}
        </ChipRow>
      ))}
    </Focusable>
    {children}
  </div>
);

/**
 * A page in a gallery: its own picture over its name, with the dot that says it is the one on the
 * plate. Both faceplates use it, each passing the preview it draws; a page that can be edited or
 * thrown away adds those to the gamepad's secondary and options buttons.
 */
export const AccessoryTile: FC<{
  label: string;
  /** Focus comes back to a tile by this label after a dialog, so it must not change with a rename. */
  focusKey?: string;
  /** What A does to this tile, for the gamepad's own legend; a tile that opens an editor says so. */
  okLabel?: string;
  selected: boolean;
  onPanel?: boolean;
  /** What the lit dot says when read aloud: each plate has its own word for its screen. */
  onPanelLabel?: string;
  onChoose: () => void;
  onEdit?: () => void;
  onDelete?: () => void;
  /** A tile that can disappear under the hand (the last free slot, a page that was thrown away). */
  vanishing?: boolean;
  /** The picture. A preview that moves while it is looked at is given the tile's own focus. */
  children: ReactNode | ((focused: boolean) => ReactNode);
}> = ({ label, focusKey, okLabel, selected, onPanel, onPanelLabel, onChoose, onEdit, onDelete, vanishing, children }) => {
  const { t } = useI18n();
  const [focused, setFocused] = useState(false);
  const tile = useRef<HTMLDivElement>(null);
  useRefocusWhenRemoved(vanishing ? tile : { current: null });
  const choose = useLive(onChoose);
  const edit = useLive(() => onEdit?.());
  const remove = useLive(() => onDelete?.());
  return (
    <Focusable ref={tile} onActivate={choose} onClick={choose} aria-label={focusKey}
      onOKActionDescription={okLabel}
      onSecondaryButton={onEdit ? edit : undefined} onSecondaryActionDescription={onEdit ? t("accessories.draw.edit") : undefined}
      onOptionsButton={onDelete ? remove : undefined} onOptionsActionDescription={onDelete ? t("accessories.draw.delete") : undefined}
      onGamepadFocus={() => setFocused(true)} onGamepadBlur={() => setFocused(false)} style={tileStyle(focused, selected)}>
      {typeof children === "function" ? children(focused) : children}
      <div style={{ display: "flex", alignItems: "center", gap: 5, maxWidth: "100%", justifyContent: "center", minWidth: 0 }}>
        {onPanel && <OnPanelDot label={onPanelLabel ?? t("accessories.badge.onPanel")} />}
        <span style={{ fontSize: theme.font.caption, fontWeight: 650, color: selected || focused ? theme.color.textPrimary : theme.color.textMuted,
          whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{label}</span>
      </div>
    </Focusable>
  );
};

/** Two tiles a row, each row its own focus group: Steam's "grid" flow sent down from the first
 *  column into the second when the tiles had different heights. */
export const TileRows: FC<{ children: ReactNode }> = ({ children }) => {
  const items = Children.toArray(children);
  const rows: ReactNode[][] = [];
  for (let i = 0; i < items.length; i += 2) rows.push(items.slice(i, i + 2));
  return (
    <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
      {rows.map((row, r) => (
        <Focusable key={r} flow-children="row" navEntryPreferPosition={NavEntryPositionPreferences.MAINTAIN_X} style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: theme.space.sm }}>
          {row}
        </Focusable>
      ))}
    </Focusable>
  );
};
