import { DialogButton, Focusable } from "@decky/ui";
import { createContext, CSSProperties, FC, ReactNode, useContext } from "react";
import { LuCheck } from "react-icons/lu";

import { theme } from "../../theme";
import { rowChipStyle } from "../chipStyle";
import { useEditorMetrics } from "./metrics";

/** Rows inside a full-screen inspector drop their outline: a faint fill when idle, an accent edge when chosen. */
export const QuietRowsContext = createContext(false);

/** The surface of a list row: outlined chips by default, the quiet look inside a `QuietRowsContext`. */
export const rowSurface = (active: boolean, quiet: boolean): CSSProperties => (quiet
  ? { ...rowChipStyle(active), background: active ? `rgba(${theme.color.accentRgb},0.16)` : theme.color.hairline, color: theme.color.textPrimary,
    boxShadow: active ? `inset 3px 0 0 ${theme.color.accent}` : "none", transition: "background 140ms ease, box-shadow 140ms ease" }
  : rowChipStyle(active));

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
}> = ({ label, onPick, active = false, note, reason, leading, trailing, ariaLabel, expanded, dense = false, clamp }) => {
  const m = useEditorMetrics();
  const quiet = useContext(QuietRowsContext);
  const second = reason ?? note;
  return (
    <DialogButton onClick={() => { if (!reason) onPick(); }} aria-label={ariaLabel ?? label} aria-pressed={expanded === undefined ? active : undefined} aria-expanded={expanded} aria-disabled={!!reason}
      style={{ ...rowSurface(active, quiet), width: "100%", minWidth: 0, height: "auto", minHeight: m.row, boxSizing: "border-box", padding: dense ? `${theme.space.xs}px ${theme.space.sm}px` : `${theme.space.xs + 2}px ${theme.space.md}px`,
        gap: dense ? theme.space.sm : theme.space.md, textAlign: "left", justifyContent: "flex-start", fontSize: m.body, lineHeight: 1.2, opacity: reason ? 0.6 : 1 }}>
      {leading && <span style={{ display: "flex", flex: "0 0 auto", alignItems: "center", justifyContent: "center" }}>{leading}</span>}
      <span style={{ display: "flex", flexDirection: "column", gap: 1, flex: "1 1 0", minWidth: 0 }}>
        <span style={{ fontSize: m.body, lineHeight: 1.2, textAlign: "left", fontWeight: active ? 700 : 500, overflowWrap: "anywhere",
          ...(clamp ? { display: "-webkit-box", WebkitBoxOrient: "vertical", WebkitLineClamp: clamp, overflow: "hidden" } : {}) }}>{label}</span>
        {second && <span style={{ fontSize: m.caption, color: theme.color.textMuted, fontWeight: 400, lineHeight: 1.25 }}>{second}</span>}
      </span>
      {trailing && <span style={{ display: "flex", flex: "0 0 auto", alignItems: "center" }}>{trailing}</span>}
    </DialogButton>
  );
};

/** Rows in one column: the d-pad walks them top to bottom, in the order they are drawn. */
export const RowList: FC<{ children: ReactNode }> = ({ children }) => (
  <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>{children}</Focusable>
);

/** A tick box that is full when on: the trailing mark of a toggle row. */
const Tick: FC<{ on: boolean }> = ({ on }) => (
  <span aria-hidden style={{ display: "flex", alignItems: "center", justifyContent: "center", width: 18, height: 18, borderRadius: theme.radius.sm / 2, fontSize: 13,
    boxShadow: `inset 0 0 0 ${on ? 0 : 1}px ${theme.color.textMuted}`, background: on ? theme.color.accent : "transparent", color: theme.color.onAccent }}>
    {on && <LuCheck />}
  </span>
);

/** A switch as a row: the name, an optional note and a tick that fills when on. */
export const ToggleRow: FC<{ label: string; checked: boolean; onChange: (checked: boolean) => void; note?: string; leading?: ReactNode }> = ({ label, checked, onChange, note, leading }) => (
  <ListRow label={label} note={note} leading={leading} active={checked} trailing={<Tick on={checked} />} onPick={() => onChange(!checked)} />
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
