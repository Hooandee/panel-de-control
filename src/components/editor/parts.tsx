import { DialogButton, Focusable, NavEntryPositionPreferences } from "@decky/ui";
import { CSSProperties, FC, ReactNode, useRef, useState } from "react";
import { LuChevronDown, LuChevronRight } from "react-icons/lu";

import { focusControl } from "../../navigation/refocusWhenRemoved";
import { theme } from "../../theme";
import { rowClass } from "./ListRow";
import { useEditorMetrics } from "./metrics";

/** Equal-width chip with the icon over its name: tools, helpers and speeds. `pressed` marks a toggle for assistive tech. */
export const Chip: FC<{ active: boolean; label: string; icon?: ReactNode; onPick: () => void; pressed?: boolean }> = ({ active, label, icon, onPick, pressed }) => (
  <DialogButton className={active ? "pdc-ed-on" : undefined} onClick={onPick} aria-label={label} aria-pressed={pressed}
    style={{ minWidth: 0, width: "auto", flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 2, padding: "6px 4px" }}>
    {icon && <span style={{ display: "flex", flex: "0 0 auto", fontSize: theme.ev.px(16) }}>{icon}</span>}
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
      <DialogButton className="pdc-ed-key" onClick={() => { if (!disabled) onPress(); }} aria-label={label} aria-disabled={disabled} {...skip}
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
      <DialogButton className="pdc-ed-action" onClick={() => { if (!disabled) onPress(); }} aria-label={label} aria-disabled={disabled} {...skip}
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
    <span className="pdc-ed-label" style={theme.ev.sectionLabel}>{label}</span>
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
  const box = useRef<HTMLDivElement>(null);
  // B inside an open section folds it, back on its header; only from the header does B leave the editor.
  const fold = (event: { preventDefault: () => void; stopPropagation: () => void }) => {
    event.preventDefault();
    event.stopPropagation();
    focusControl(box.current?.querySelector<HTMLElement>(".DialogButton"));
    setOpen(false);
  };
  return (
    <div ref={box} style={{ display: "flex", flexDirection: "column", gap: row ? 0 : theme.space.sm }}>
      {row ? (
        <DialogButton className={rowClass(false)} onClick={() => setOpen(!open)} aria-expanded={open} aria-label={label}
          style={{ display: "flex", alignItems: "center", width: "100%", minWidth: 0, height: "auto", minHeight: theme.ev.frame(m).row, boxSizing: "border-box", padding: `${theme.space.xs + 2}px ${theme.ev.frame(m).rowPad}`,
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
      {open && (
        <Focusable flow-children="column" onCancelButton={fold as never} style={{ display: "flex", flexDirection: "column", gap: row ? 0 : theme.space.sm }}>{children}</Focusable>
      )}
    </div>
  );
};

export interface PadHint {
  glyph: string;
  label: string;
  /** Pressed by touch or mouse too: the footer is where leaving, undo and saving live. */
  onPress?: () => void;
  disabled?: boolean;
  /** Accessible name when it differs from the label (two actions on one hint). */
  ariaLabel?: string;
}

/**
 * The buttons with a picture instead of a letter, drawn rather than typed: the theme's font has no View or Menu
 * symbol and fell back to one a few pixels wide.
 */
const stroke = { fill: "none", stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round", strokeLinejoin: "round" } as const;
const GLYPH_ICONS: Record<string, ReactNode> = {
  "⧉": <svg viewBox="0 0 16 16" width="1.1em" height="1.1em"><rect x="2.5" y="2.5" width="7" height="7" rx="1.5" {...stroke} /><rect x="6.5" y="6.5" width="7" height="7" rx="1.5" fill="currentColor" /></svg>,
  "≡": <svg viewBox="0 0 16 16" width="1.1em" height="1.1em"><path d="M3 4.5h10M3 8h10M3 11.5h10" {...stroke} strokeWidth={1.8} /></svg>,
  "✚": <svg viewBox="0 0 16 16" width="1.1em" height="1.1em"><path d="M6 1.5h4v4.5h4.5v4H10v4.5H6V10H1.5V6H6z" fill="currentColor" /></svg>,
};

const glyphStyle: CSSProperties = {
  display: "inline-flex", alignItems: "center", justifyContent: "center", boxSizing: "border-box", minWidth: "1.5em", height: "1.5em", padding: "0 0.35em",
  borderRadius: "0.75em", background: theme.ev.text, color: theme.ev.surface, fontSize: "0.8em", fontWeight: 700, lineHeight: 1,
};

/**
 * The gamepad map of a full-screen editor, as the footer of a console page: one fixed-height line that never wraps, so nothing
 * moves when the hints change. Hints with an action are buttons for touch and mouse; the gamepad presses them through the frame.
 */
export const HintBar: FC<{ items: PadHint[]; status?: ReactNode; height?: string | number; gutter?: string | number }> = ({ items, status, height, gutter }) => {
  const m = useEditorMetrics();
  return (
    <div role="toolbar" style={{ display: "flex", alignItems: "center", gap: theme.space.md, height: height ?? m.hintBar, boxSizing: "border-box", padding: `0 ${typeof gutter === "number" || gutter === undefined ? `${gutter ?? theme.space.md}px` : gutter}`,
      overflow: "hidden", whiteSpace: "nowrap", fontSize: theme.ev.fontBody, color: theme.ev.text }}>
      <span style={{ flex: "1 1 0", minWidth: 0, overflow: "hidden", display: "flex", alignItems: "center", fontSize: theme.ev.fontCaption, color: theme.ev.textMuted }}>{status}</span>
      {items.map((item) => {
        const content = (
          <>
            {item.glyph.split(" ").map((part) => (
              <span key={part} aria-hidden data-pdc-own-font style={GLYPH_ICONS[part] ? { ...glyphStyle, padding: 0 } : glyphStyle}>{GLYPH_ICONS[part] ?? part}</span>
            ))}
            {item.label}
          </>
        );
        const look: CSSProperties = { display: "inline-flex", alignItems: "center", gap: theme.space.sm, flex: "0 0 auto", opacity: item.disabled ? 0.4 : 1 };
        return item.onPress ? (
          <span key={item.glyph + item.label} role="button" tabIndex={-1} aria-label={item.ariaLabel ?? item.label} aria-disabled={item.disabled}
            onClick={() => { if (!item.disabled) item.onPress?.(); }} style={{ ...look, cursor: item.disabled ? "default" : "pointer" }}>{content}</span>
        ) : (
          <span key={item.glyph + item.label} style={look}>{content}</span>
        );
      })}
    </div>
  );
};
