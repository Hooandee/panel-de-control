import { DialogButton, Focusable, NavEntryPositionPreferences } from "@decky/ui";
import { CSSProperties, FC, ReactNode, useState } from "react";
import { LuChevronDown, LuChevronRight } from "react-icons/lu";

import { theme } from "../../theme";
import { iconChipStyle, rowChipStyle } from "../chipStyle";
import { useEditorMetrics } from "./metrics";

/** Equal-width chip with the icon over its name: tools, helpers and speeds. `pressed` marks a toggle for assistive tech. */
export const Chip: FC<{ active: boolean; label: string; icon?: ReactNode; onPick: () => void; pressed?: boolean }> = ({ active, label, icon, onPick, pressed }) => (
  <DialogButton onClick={onPick} aria-label={label} aria-pressed={pressed} style={{ ...iconChipStyle(active), minWidth: 0, width: "auto" }}>
    {icon && <span style={{ display: "flex", flex: "0 0 auto", fontSize: 16 }}>{icon}</span>}
    <span style={{ maxWidth: "100%", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontSize: theme.font.caption, lineHeight: 1.25 }}>{label}</span>
  </DialogButton>
);

/** A chip that is on or off (mirror, onion skin, snap). */
export const ToggleChip: FC<{ checked: boolean; label: string; icon?: ReactNode; onChange: (checked: boolean) => void }> = ({ checked, label, icon, onChange }) => (
  <Chip active={checked} pressed={checked} label={label} icon={icon} onPick={() => onChange(!checked)} />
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
          fontSize: m.body + 3, opacity: disabled ? 0.4 : 1 }}>
        <span style={{ display: "flex", flex: "0 0 auto", width: "1em", height: "1em", fontSize: m.body + 3 }}>{children}</span>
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
          gap: stacked ? 2 : theme.space.sm, fontSize: stacked ? m.caption : m.body, lineHeight: 1.15, textAlign: "center", opacity: disabled ? 0.4 : 1, ...(tone === "danger" && !disabled ? { color: theme.color.danger } : {}) }}>
        <span style={{ display: "flex", flex: "0 0 auto", fontSize: m.body + 3 }}>{icon}</span>
        <span style={{ minWidth: 0, overflowWrap: "anywhere", fontSize: stacked ? m.caption : m.body, lineHeight: 1.15 }}>{label}</span>
      </DialogButton>
    </Slot>
  );
};

/** A titled group inside the inspector column. */
export const InspectorGroup: FC<{ label: string; children: ReactNode }> = ({ label, children }) => (
  <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
    <span style={theme.sectionLabel}>{label}</span>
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
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
      {row ? (
        <DialogButton onClick={() => setOpen(!open)} aria-expanded={open} aria-label={label}
          style={{ ...rowChipStyle(false), width: "100%", minWidth: 0, height: "auto", minHeight: m.row, boxSizing: "border-box", padding: `${theme.space.xs + 2}px ${theme.space.md}px`,
            gap: theme.space.md, textAlign: "left", justifyContent: "flex-start", fontSize: m.body, lineHeight: 1.2 }}>
          <span style={{ display: "flex", flexDirection: "column", gap: 1, flex: "1 1 0", minWidth: 0 }}>
            <span style={{ fontWeight: 500, overflowWrap: "anywhere" }}>{label}</span>
            {summary && <span style={{ fontSize: m.caption, color: theme.color.textMuted, fontWeight: 400, lineHeight: 1.25, overflowWrap: "anywhere" }}>{summary}</span>}
          </span>
          <span style={{ display: "flex", flex: "0 0 auto", color: theme.color.textMuted }}>{chevron}</span>
        </DialogButton>
      ) : (
        <DialogButton onClick={() => setOpen(!open)} aria-expanded={open} aria-label={label}
          style={{ minWidth: 0, width: "auto", padding: `${theme.space.sm}px ${theme.space.md}px`, display: "flex", alignItems: "center", gap: theme.space.sm, fontSize: theme.font.body }}>
          {chevron}
          <span style={{ flex: 1, textAlign: "left" }}>{label}</span>
        </DialogButton>
      )}
      {open && children}
    </div>
  );
};

export interface PadHint { glyph: string; label: string }

/** The gamepad map as a compact line: each button in a small tag, then what it does. Display only, never focusable. */
export const PadLegend: FC<{ items: PadHint[] }> = ({ items }) => (
  <div role="note" style={{ display: "flex", flexWrap: "wrap", gap: `2px ${theme.space.md}px`, fontSize: theme.font.caption, color: theme.color.textMuted }}>
    {items.map((item) => (
      <span key={item.glyph + item.label} style={{ display: "inline-flex", alignItems: "center", gap: theme.space.xs, whiteSpace: "nowrap" }}>
        <span style={{ padding: "0 5px", borderRadius: theme.radius.sm, boxShadow: `inset 0 0 0 1px ${theme.color.outline}`, color: theme.color.textPrimary, fontWeight: 700 }}>{item.glyph}</span>
        {item.label}
      </span>
    ))}
  </div>
);

/** The gamepad map of a full-screen editor: one fixed-height line that never wraps, so nothing under it moves when the hints change. */
export const HintBar: FC<{ items: PadHint[] }> = ({ items }) => {
  const m = useEditorMetrics();
  return (
    <div role="note" style={{ display: "flex", alignItems: "center", gap: theme.space.lg, height: m.hintBar, flex: "0 0 auto", boxSizing: "border-box", padding: `0 ${theme.space.md}px`,
      overflow: "hidden", whiteSpace: "nowrap", fontSize: m.caption, color: theme.color.textMuted, background: theme.color.surfaceRaised, boxShadow: `inset 0 1px 0 ${theme.color.hairline}` }}>
      {items.map((item) => (
        <span key={item.glyph + item.label} style={{ display: "inline-flex", alignItems: "center", gap: theme.space.xs, flex: "0 0 auto" }}>
          <span style={{ padding: "0 5px", borderRadius: theme.radius.sm, boxShadow: `inset 0 0 0 1px ${theme.color.outline}`, color: theme.color.textPrimary, fontWeight: 700 }}>{item.glyph}</span>
          {item.label}
        </span>
      ))}
    </div>
  );
};
