import { DialogButton, Focusable, NavEntryPositionPreferences } from "@decky/ui";
import { FC, ReactNode, useState } from "react";
import { LuChevronDown, LuChevronRight } from "react-icons/lu";

import { theme } from "../../theme";
import { iconChipStyle } from "../chipStyle";

/** Equal-width chip with the icon over its name: tools, helpers and speeds. `pressed` marks a toggle for assistive tech. */
export const Chip: FC<{ active: boolean; label: string; icon?: ReactNode; onPick: () => void; pressed?: boolean }> = ({ active, label, icon, onPick, pressed }) => (
  <DialogButton onClick={onPick} aria-label={label} aria-pressed={pressed} style={{ ...iconChipStyle(active), minWidth: 0, width: "auto" }}>
    {icon && <span style={{ display: "flex", fontSize: 16 }}>{icon}</span>}
    <span style={{ maxWidth: "100%", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{label}</span>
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

// Never `disabled`: Steam drops gamepad focus when the focused control becomes disabled.
export const IconButton: FC<{ label: string; onPress: () => void; disabled?: boolean; children: ReactNode }> = ({ label, onPress, disabled, children }) => (
  <DialogButton onClick={() => { if (!disabled) onPress(); }} aria-label={label} aria-disabled={disabled}
    style={{ minWidth: 0, width: 40, height: 34, padding: 0, display: "flex", alignItems: "center", justifyContent: "center", flex: "0 0 auto",
      opacity: disabled ? 0.4 : 1 }}>
    {children}
  </DialogButton>
);

/** A titled group inside the inspector column. */
export const InspectorGroup: FC<{ label: string; children: ReactNode }> = ({ label, children }) => (
  <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
    <span style={theme.sectionLabel}>{label}</span>
    {children}
  </div>
);

/** A section the user opens on demand (advanced options): the header is one button, the body stays out of the focus order while closed. */
export const Collapsible: FC<{ label: string; defaultOpen?: boolean; children: ReactNode }> = ({ label, defaultOpen = false, children }) => {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
      <DialogButton onClick={() => setOpen(!open)} aria-expanded={open} aria-label={label}
        style={{ minWidth: 0, width: "auto", padding: `${theme.space.sm}px ${theme.space.md}px`, display: "flex", alignItems: "center", gap: theme.space.sm, fontSize: theme.font.body }}>
        {open ? <LuChevronDown /> : <LuChevronRight />}
        <span style={{ flex: 1, textAlign: "left" }}>{label}</span>
      </DialogButton>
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
