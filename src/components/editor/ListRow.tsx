import { DialogButton, Focusable } from "@decky/ui";
import { FC, ReactNode } from "react";
import { LuCheck } from "react-icons/lu";

import { theme } from "../../theme";
import { useEditorMetrics } from "./metrics";

/** The class of a flat row: no box, a hairline under it, the chosen one in the accent; Steam and the theme paint the focus. */
export const rowClass = (active: boolean): string => `pdc-ed-row${active ? " pdc-ed-on" : ""}`;

/**
 * One choice per row: an optional leading visual, the full name (it wraps, never truncates) and a
 * second line for a note or the reason it cannot be picked. Dimmed, never `disabled`, so the gamepad focus stays.
 */
export const ListRow: FC<{
  label: string;
  onPick: () => void;
  active?: boolean;
  /** Under the name, always shown. */
  note?: string;
  /** Why it cannot be picked: shown under the name and blocks the press. */
  reason?: string;
  leading?: ReactNode;
  trailing?: ReactNode;
  /** Accessible name when it differs from `label`. */
  ariaLabel?: string;
  /** The row opens and closes a block under it. */
  expanded?: boolean;
  /** Tighter gaps and padding, for rows that share the line with other controls. */
  dense?: boolean;
  /** Longest the name gets, in lines, before it ends in an ellipsis (the full name stays in the accessible name). */
  clamp?: number;
  /** Gamepad actions of the row besides A, with their footer labels (X and Y). */
  pad?: { ok?: string; secondary?: { label: string; onPress: () => void }; options?: { label: string; onPress: () => void } };
  /** A touch on the trailing visual does this instead of picking the row (the gamepad reaches it through `pad`). */
  onTrailing?: () => void;
}> = ({ label, onPick, active = false, note, reason, leading, trailing, ariaLabel, expanded, dense = false, clamp, pad, onTrailing }) => {
  const m = useEditorMetrics();
  const second = reason ?? note;
  const hasTrailing = !!(trailing ?? (active && expanded === undefined));
  return (
    <DialogButton className={`${rowClass(active)}${second ? " pdc-ed-two" : ""}`} onClick={(event) => { if (onTrailing && (event.target as Element | null)?.closest?.("[data-row-trailing]")) { onTrailing(); return; } if (!reason) onPick(); }} aria-label={ariaLabel ?? label} aria-pressed={expanded === undefined ? active : undefined} aria-expanded={expanded} aria-disabled={!!reason}
      onOKActionDescription={pad?.ok}
      onSecondaryButton={pad?.secondary?.onPress} onSecondaryActionDescription={pad?.secondary?.label}
      onOptionsButton={pad?.options?.onPress} onOptionsActionDescription={pad?.options?.label}
      style={{ display: "flex", alignItems: "center", width: "100%", minWidth: 0, height: "auto", minHeight: dense ? m.row : theme.ev.frame(m).row, boxSizing: "border-box", padding: dense ? `${theme.space.xs}px ${theme.space.sm}px` : `${second ? theme.space.sm : theme.space.xs + 2}px ${theme.ev.frame(m).rowPad}`,
        gap: dense ? theme.space.sm : theme.space.md, textAlign: "left", justifyContent: "flex-start", fontSize: theme.ev.fontBody, lineHeight: 1.2, opacity: reason ? 0.6 : 1 }}>
      {/* A grid so a note sits under the name and the leading visual and the trailing value stay level with the name. */}
      <span style={{ display: "grid", gridTemplateColumns: `${leading ? "auto " : ""}minmax(min-content, 1fr)${hasTrailing ? " auto" : ""}`, columnGap: dense ? theme.space.sm : theme.space.md, rowGap: 2, alignItems: "center", width: "100%", minWidth: 0 }}>
        {leading && <span style={{ gridRow: 1, display: "flex", alignItems: "center", justifyContent: "center" }}>{leading}</span>}
        <span style={{ gridRow: 1, fontSize: theme.ev.fontBody, lineHeight: 1.2, textAlign: "left", fontWeight: 500, overflowWrap: "break-word",
          ...(clamp ? { display: "-webkit-box", WebkitBoxOrient: "vertical", WebkitLineClamp: clamp, overflow: "hidden" } : {}) }}>{label}</span>
        {hasTrailing && <span data-row-trailing={onTrailing ? "" : undefined} style={{ gridRow: 1, display: "flex", alignItems: "center", minWidth: 0, overflow: "hidden", ...(onTrailing ? { padding: theme.space.xs, margin: -theme.space.xs } : {}) }}>{trailing ?? <Check on />}</span>}
        {second && <span data-row-note style={{ gridRow: 2, gridColumn: leading ? 2 : 1, fontSize: theme.ev.fontCaption, color: theme.ev.textMuted, fontWeight: 400, lineHeight: 1.25 }}>{second}</span>}
      </span>
    </DialogButton>
  );
};

/** Rows in one column: the d-pad walks them top to bottom, in the order they are drawn. */
export const RowList: FC<{ children: ReactNode; gap?: number }> = ({ children, gap = 0 }) => (
  <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap }}>{children}</Focusable>
);

/** The check of a chosen row, in the row's own colour. */
const Check: FC<{ on: boolean }> = ({ on }) => (
  <span aria-hidden style={{ display: "flex", alignItems: "center", justifyContent: "center", width: theme.ev.px(18), height: theme.ev.px(18), fontSize: theme.ev.px(16) }}>{on && <LuCheck />}</span>
);

/** A switch as a row: the name, an optional note and a tick that fills when on. */
export const ToggleRow: FC<{ label: string; checked: boolean; onChange: (checked: boolean) => void; note?: string; leading?: ReactNode }> = ({ label, checked, onChange, note, leading }) => (
  <ListRow label={label} note={note} leading={leading} active={checked} trailing={<Check on={checked} />} onPick={() => onChange(!checked)} />
);

/** One of a few choices as rows (the chosen one filled), for names too long for a segmented bar. */
export function ChoiceRows<T extends string>({ options, value, onChange }: { options: { value: T; label: string; note?: string }[]; value: T | null; onChange: (value: T) => void }) {
  return (
    <RowList>
      {options.map((option) => (
        <ListRow key={option.value} label={option.label} note={option.note} active={option.value === value} onPick={() => onChange(option.value)}
          trailing={option.value === value ? <LuCheck /> : undefined} />
      ))}
    </RowList>
  );
}
