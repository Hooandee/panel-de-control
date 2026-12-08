import { DialogButton, Focusable, NavEntryPositionPreferences } from "@decky/ui";
import { CSSProperties, FC, ReactNode, useState } from "react";
import { LuChevronDown, LuChevronRight } from "react-icons/lu";

import { theme } from "../../theme";
import { rowClass } from "./ListRow";
import { useEditorMetrics } from "./metrics";

/** Equal-width chip with the icon over its name: tools, helpers and speeds. `pressed` marks a toggle for assistive tech. */
export const Chip: FC<{ active: boolean; label: string; icon?: ReactNode; onPick: () => void; pressed?: boolean }> = ({ active, label, icon, onPick, pressed }) => (
  <DialogButton className={active ? "pdc-ed-on" : undefined} onClick={onPick} aria-label={label} aria-pressed={pressed}
    style={{ minWidth: 0, width: "auto", flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 2, padding: "6px 4px" }}>
    {icon && <span style={{ display: "flex", flex: "0 0 auto", fontSize: 16 }}>{icon}</span>}
    <span style={{ maxWidth: "100%", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontSize: theme.ev.fontCaption, lineHeight: 1.25 }}>{label}</span>
  </DialogButton>
);

// Stacked rows keep the column: Steam would otherwise enter each row at its first chip.
export const ChipRow: FC<{ children: ReactNode }> = ({ children }) => (
  <Focusable flow-children="row" navEntryPreferPosition={NavEntryPositionPreferences.MAINTAIN_X} style={{ display: "flex", gap: theme.space.xs }}>{children}</Focusable>
);

/**
 * Never `disabled`: Steam drops gamepad focus when the focused control becomes disabled. A dimmed one that
 * nothing can press is skipped by the d-pad, except while it holds the focus (pressing the last undo dims it).
 */
function useSkippedWhenDimmed(dimmed: boolean | undefined) {
  const [held, setHeld] = useState(false);
  return {
    focusable: !dimmed || held,
    onGamepadFocus: () => setHeld(true),
    onGamepadBlur: () => setHeld(false),
  } as const;
}

/**
 * A theme may force `width: 100%` on every `.DialogButton`, beating any inline width. The button fills a
 * wrapper that owns the size, so the width is the wrapper's whatever a theme or Steam says.
 */
const Slot: FC<{ children: ReactNode; style: CSSProperties }> = ({ children, style }) => (
  <div style={{ display: "flex", minWidth: 0, maxWidth: "100%", boxSizing: "border-box", ...style }}>{children}</div>
);

export const IconButton: FC<{ label: string; onPress: () => void; disabled?: boolean; children: ReactNode }> = ({ label, onPress, disabled, children }) => {
  const m = useEditorMetrics();
  const skip = useSkippedWhenDimmed(disabled);
  return (
    <Slot style={{ width: m.iconW, flex: "0 0 auto" }}>
      <DialogButton onClick={() => { if (!disabled) onPress(); }} aria-label={label} aria-disabled={disabled} {...skip}
        style={{ minWidth: 0, width: "100%", height: m.iconH, padding: 0, display: "flex", alignItems: "center", justifyContent: "center",
          fontSize: theme.ev.plus(theme.ev.fontBody, 3), opacity: disabled ? 0.4 : 1, }}>
        <span style={{ display: "flex", flex: "0 0 auto", width: "1em", height: "1em", fontSize: theme.ev.plus(theme.ev.fontBody, 3) }}>{children}</span>
      </DialogButton>
    </Slot>
  );
};

/** An icon with its full name beside it: the label never truncates, it wraps. `tone="danger"` colors a destructive action. */
export const ActionButton: FC<{ label: string; icon: ReactNode; onPress: () => void; disabled?: boolean; tone?: "danger"; grow?: boolean; stacked?: boolean }> = ({ label, icon, onPress, disabled, tone, grow = false, stacked = false }) => {
  const m = useEditorMetrics();
  const skip = useSkippedWhenDimmed(disabled);
  return (
    <Slot style={{ flex: grow ? "1 1 0" : "0 0 auto" }}>
      <DialogButton onClick={() => { if (!disabled) onPress(); }} aria-label={label} aria-disabled={disabled} {...skip}
        style={{ minWidth: 0, width: "100%", height: "auto", minHeight: m.iconH, padding: stacked ? theme.space.xs : `${theme.space.xs}px ${theme.space.sm}px`, display: "flex", flexDirection: stacked ? "column" : "row", alignItems: "center", justifyContent: "center",
          gap: stacked ? 2 : theme.space.sm, fontSize: stacked ? theme.ev.fontCaption : theme.ev.fontBody, lineHeight: 1.15, textAlign: "center", opacity: disabled ? 0.4 : 1, ...(tone === "danger" && !disabled ? { color: theme.color.danger } : {}) }}>
        <span style={{ display: "flex", flex: "0 0 auto", fontSize: theme.ev.plus(theme.ev.fontBody, 3) }}>{icon}</span>
        <span style={{ minWidth: 0, overflowWrap: "anywhere", fontSize: stacked ? theme.ev.fontCaption : theme.ev.fontBody, lineHeight: 1.15 }}>{label}</span>
      </DialogButton>
    </Slot>
  );
};

/** A titled group inside the inspector column. */
export const InspectorGroup: FC<{ label: string; children: ReactNode }> = ({ label, children }) => (
  <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
    <span style={theme.ev.sectionLabel}>{label}</span>
    {children}
  </div>
);

/**
 * A section the user opens on demand (advanced options): the header is one button, the body stays out of the focus order while closed.
 * `variant="row"` draws the header as a list row (outlined, with `summary` under the name) to sit among them.
 */
export const Collapsible: FC<{ label: string; defaultOpen?: boolean; variant?: "row"; summary?: string; children: ReactNode }> = ({ label, defaultOpen = false, variant, summary, children }) => {
  const [open, setOpen] = useState(defaultOpen);
  const m = useEditorMetrics();
  const row = variant === "row";
  const chevron = open ? <LuChevronDown /> : <LuChevronRight />;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: row ? 0 : theme.space.sm }}>
      {row ? (
        <DialogButton className={rowClass(false)} onClick={() => setOpen(!open)} aria-expanded={open} aria-label={label}
          style={{ display: "flex", alignItems: "center", width: "100%", minWidth: 0, height: "auto", minHeight: m.row, boxSizing: "border-box", padding: `${theme.space.xs + 2}px ${theme.space.md}px`,
            gap: theme.space.md, textAlign: "left", justifyContent: "flex-start", fontSize: theme.ev.fontBody, lineHeight: 1.2 }}>
          <span style={{ display: "flex", flexDirection: "column", gap: 1, flex: "1 1 0", minWidth: 0 }}>
            <span style={{ fontWeight: 500, overflowWrap: "anywhere" }}>{label}</span>
            {summary && <span style={{ fontSize: theme.ev.fontCaption, color: theme.ev.textMuted, fontWeight: 400, lineHeight: 1.25, overflowWrap: "anywhere" }}>{summary}</span>}
          </span>
          <span style={{ display: "flex", flex: "0 0 auto", color: theme.ev.textMuted }}>{chevron}</span>
        </DialogButton>
      ) : (
        <DialogButton onClick={() => setOpen(!open)} aria-expanded={open} aria-label={label}
          style={{ minWidth: 0, width: "auto", padding: `${theme.space.sm}px ${theme.space.md}px`, display: "flex", alignItems: "center", gap: theme.space.sm, fontSize: theme.ev.fontBody }}>
          {chevron}
          <span style={{ flex: 1, textAlign: "left" }}>{label}</span>
        </DialogButton>
      )}
      {open && children}
    </div>
  );
};

export interface PadHint { glyph: string; label: string }

/** The gamepad map of a full-screen editor: one fixed-height line that never wraps, so nothing under it moves when the hints change. */
export const HintBar: FC<{ items: PadHint[] }> = ({ items }) => {
  const m = useEditorMetrics();
  return (
    <div role="note" style={{ display: "flex", alignItems: "center", justifyContent: "flex-end", gap: theme.space.lg, height: m.hintBar, flex: "0 0 auto", boxSizing: "border-box", padding: `0 ${theme.space.md}px`,
      overflow: "hidden", whiteSpace: "nowrap", fontSize: theme.ev.fontCaption, color: theme.ev.textMuted, boxShadow: `inset 0 1px 0 ${theme.ev.hairline}` }}>
      {items.map((item) => (
        <span key={item.glyph + item.label} style={{ display: "inline-flex", alignItems: "center", gap: theme.space.xs, flex: "0 0 auto" }}>
          <span aria-hidden style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", boxSizing: "border-box", minWidth: "1.7em", height: "1.7em", padding: "0 0.4em", borderRadius: "0.85em",
            background: theme.ev.textMuted, color: theme.ev.surface, fontWeight: 700, lineHeight: 1 }}>{item.glyph}</span>
          {item.label}
        </span>
      ))}
    </div>
  );
};
