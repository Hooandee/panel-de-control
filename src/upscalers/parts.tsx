import { Focusable } from "@decky/ui";
import { useEffect, useRef, useState, type FC, type ReactNode, type Ref } from "react";
import { LuCheck, LuChevronDown, LuChevronRight } from "react-icons/lu";

import { segmentGroupStyle, segmentItemStyle } from "../components/segmented";
import { createThemeNavigationAccess } from "../themes/runtime/navigationAccess";
import { theme } from "../theme";
import { DuoDropdown } from "./DuoDropdown";
import type { UpscalerStatus } from "./types";

const navigation = createThemeNavigationAccess({ allowInactiveContext: true });

/** Hands the gamepad focus to the first control inside `root`, for when the control that held it is about to disappear. */
export function focusFirstIn(root: HTMLElement | null) {
  window.setTimeout(() => {
    const target = root?.querySelector<HTMLElement>("[role=button], button, .Focusable");
    if (target?.isConnected) navigation.focus(target);
  }, 50);
}

export const MOTION_CSS = `
@keyframes pdc-up-spin { to { transform: rotate(360deg); } }
@keyframes pdc-up-shimmer { 0% { opacity: .35; } 50% { opacity: .7; } 100% { opacity: .35; } }
@keyframes pdc-up-in { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) {
  [data-pdc-up-motion] { animation: none !important; transition: none !important; }
}`;

export const statusColor = (status: UpscalerStatus | null): string => {
  switch (status) {
    case "active": return theme.color.ok;
    case "broken": return theme.color.danger;
    case "loaded":
    case "pending":
    case "not_run": return theme.color.accent;
    default: return theme.color.textMuted;
  }
};

export const Spinner: FC<{ size?: number }> = ({ size = 14 }) => (
  <span
    data-pdc-up-motion
    style={{
      width: size, height: size, flexShrink: 0, borderRadius: "50%",
      border: `2px solid ${theme.color.hairline}`, borderTopColor: theme.color.accent,
      animation: "pdc-up-spin 800ms linear infinite", display: "inline-block",
    }}
  />
);

export const Skeleton: FC<{ height: number; width?: string }> = ({ height, width = "100%" }) => (
  <div
    data-pdc-up-motion
    style={{
      height, width, borderRadius: theme.radius.sm, background: theme.color.hairline,
      animation: "pdc-up-shimmer 1.2s ease-in-out infinite",
    }}
  />
);

export const Dot: FC<{ color: string }> = ({ color }) => (
  <span style={{ width: 8, height: 8, borderRadius: 4, background: color, flexShrink: 0, display: "inline-block" }} />
);

export const Chip: FC<{ children: ReactNode }> = ({ children }) => (
  <span style={{
    fontSize: theme.font.caption, fontWeight: 700, padding: "1px 7px", borderRadius: 999, flexShrink: 0,
    color: theme.color.textPrimary, boxShadow: `inset 0 0 0 1px ${theme.color.outline}`, background: theme.color.hairline,
  }}>
    {children}
  </span>
);

/** Width of one rating column: the header label above it wraps inside the same width, so labels never overlap. */
export const BAR_COLUMN = 48;

export const Bars: FC<{ value: number }> = ({ value }) => (
  <span style={{ display: "inline-flex", justifyContent: "center", gap: 2, width: BAR_COLUMN, flexShrink: 0 }}>
    {[1, 2, 3].map((n) => (
      <span key={n} style={{ width: 10, height: 4, borderRadius: 2, background: "currentColor", opacity: n <= value ? 0.9 : 0.25 }} />
    ))}
  </span>
);

export interface SegmentOption<T extends string> {
  value: T;
  label: string;
  caption?: ReactNode;
  icon?: ReactNode;
}

/** Panel's own segmented look (themes restyle it by its default values, so they are kept untouched). */
export function SegmentRow<T extends string>({ options, value, onChange, vertical = false, disabled = false, compact = false }: {
  options: SegmentOption<T>[];
  value: T | null;
  onChange: (value: T) => void;
  vertical?: boolean;
  disabled?: boolean;
  compact?: boolean;
}) {
  return (
    <Focusable
      flow-children={vertical ? "column" : "row"}
      style={{ ...segmentGroupStyle, display: "grid", gridTemplateColumns: vertical ? "1fr" : `repeat(${options.length}, 1fr)` }}
    >
      {options.map((option) => {
        const active = option.value === value;
        return (
          <Focusable
            key={option.value}
            onActivate={() => { if (!disabled) onChange(option.value); }}
            onClick={() => { if (!disabled) onChange(option.value); }}
            style={{
              ...segmentItemStyle(active),
              opacity: disabled ? 0.45 : 1,
              flexDirection: !vertical && option.caption ? "column" : "row",
              minWidth: 0,
              fontSize: !vertical && (compact || option.caption) ? theme.font.caption - 1 : theme.font.body,
              gap: !vertical && option.caption ? 2 : 5,
              justifyContent: vertical ? "space-between" : "center",
              padding: `${theme.space.sm}px ${!vertical && (compact || option.caption) ? 1 : theme.space.sm}px`,
              whiteSpace: "normal",
              textAlign: vertical ? "left" : "center",
              lineHeight: 1.2,
            }}
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: theme.space.xs }}>{option.icon}{option.label}</span>
            {option.caption && <span style={{ fontSize: theme.font.caption, fontWeight: 400, opacity: 0.8, flexShrink: 0 }}>{option.caption}</span>}
          </Focusable>
        );
      })}
    </Focusable>
  );
}

export const Label: FC<{ children: ReactNode; aside?: ReactNode }> = ({ children, aside }) => (
  <div style={{ ...theme.sectionLabel, margin: `${theme.space.md}px 0 ${theme.space.xs}px`, display: "flex", alignItems: "baseline" }}>
    <span style={{ flex: 1 }}>{children}</span>
    {aside}
  </div>
);

export const Note: FC<{ children: ReactNode; tone?: "warn" | "danger" }> = ({ children, tone }) => (
  <div style={{
    fontSize: theme.font.caption, lineHeight: 1.35,
    color: tone === "danger" ? theme.color.danger : tone === "warn" ? theme.color.warn : theme.color.textMuted,
  }}>
    {children}
  </div>
);

export const Row: FC<{ children: ReactNode }> = ({ children }) => (
  <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.xs }}>{children}</Focusable>
);

/** A Panel card used as a button: themes turn this exact style into their keys. */
export const ActionButton: FC<{
  label: string;
  onPress: () => void;
  primary?: boolean;
  danger?: boolean;
  busy?: boolean;
  disabled?: boolean;
  buttonRef?: Ref<HTMLDivElement>;
}> = ({ label, onPress, primary, danger, busy, disabled, buttonRef }) => (
  <Focusable
    ref={buttonRef}
    onActivate={() => { if (!disabled && !busy) onPress(); }}
    onClick={() => { if (!disabled && !busy) onPress(); }}
    style={{
      ...theme.card,
      ...(primary ? { background: theme.color.accent, boxShadow: "none" } : {}),
      flex: "1 1 0", minWidth: 0, padding: `${theme.space.sm}px ${theme.space.xs}px`,
      color: primary ? theme.color.onAccent : danger ? theme.color.danger : theme.color.textPrimary,
      fontWeight: 600, fontSize: theme.font.body, textAlign: "center",
      opacity: disabled ? 0.45 : 1, display: "flex", alignItems: "center", justifyContent: "center", gap: theme.space.xs,
      cursor: "pointer",
    }}
  >
    {busy && <Spinner size={12} />}
    {label}
  </Focusable>
);

export function PickerButton<T extends string>({ label, value, options, onChange, disabled, badge, showLabel = false, duo = false, controlId, ready = true }: {
  label: string;
  value: T;
  options: { value: T; label: ReactNode; caption?: string; valueLabel?: string; description?: string }[];
  onChange: (value: T) => void;
  disabled?: boolean;
  badge?: ReactNode;
  showLabel?: boolean;
  duo?: boolean;
  controlId?: string;
  ready?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLDivElement>(null);
  const selectedOption = useRef<HTMLDivElement>(null);
  const restoreFocus = useRef(false);
  useEffect(() => {
    if (!open && !restoreFocus.current) return;
    const target = open ? selectedOption.current : trigger.current;
    restoreFocus.current = false;
    // Steam finishes activation on the old node before accepting the replacement focus.
    const timer = window.setTimeout(() => {
      if (target?.isConnected) navigation.focus(target);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [open]);
  const close = () => {
    restoreFocus.current = true;
    setOpen(false);
  };
  const selectedIndex = Math.max(0, options.findIndex((option) => option.value === value));
  const current = options[selectedIndex]?.value === value ? options[selectedIndex] : undefined;
  const description = [current?.valueLabel, current?.description].filter(Boolean).join(". ");
  const toggle = () => { if (!disabled) { if (open) close(); else setOpen(true); } };
  if (duo) return <DuoDropdown controlId={controlId ?? label} label={label} value={value} disabled={disabled} ready={ready} badge={badge}
    leading={showLabel ? <span data-pdc-duo-label style={{ color: theme.color.textPrimary, fontSize: theme.font.body, fontWeight: 400, lineHeight: "normal", whiteSpace: "normal", overflowWrap: "anywhere", textAlign: "left", textTransform: "none" }}>{label}</span> : undefined}
    options={options.map((option) => ({ value: option.value, label: option.caption
      ? <span style={{ display: "flex", flexDirection: "column" }}>{option.label}<span style={{ fontSize: theme.font.caption }}>{option.caption}</span></span>
      : option.label }))} onChange={onChange} />;
  return (
    <Focusable flow-children="column" style={{ width: "100%", minWidth: 0, display: "flex", flexDirection: "column", opacity: disabled ? 0.45 : 1 }}>
      <Focusable data-pdc-part="surface-action" ref={trigger} role="button" aria-label={label} aria-description={description || undefined} aria-expanded={open} aria-disabled={disabled}
        onActivate={toggle} onClick={toggle} onCancel={open ? (event) => { event.stopPropagation(); close(); } : undefined}
        style={{ width: "100%", minWidth: 0, cursor: "pointer" }}>
        <div style={{ ...theme.card, boxSizing: "border-box", width: "100%", padding: `${theme.space.sm}px ${theme.space.md}px`, display: "flex", alignItems: "center", gap: theme.space.xs }}>
        {showLabel && <span style={{ flex: 1, minWidth: 0, fontSize: theme.font.body, color: theme.color.textPrimary }}>{label}</span>}
        <span style={{ flex: showLabel ? "0 1 auto" : 1, minWidth: 0, display: "flex", flexWrap: "wrap", alignItems: "center", gap: theme.space.xs,
          fontSize: theme.font.body, fontWeight: 600, color: theme.color.textPrimary, whiteSpace: "normal", overflowWrap: "anywhere" }}>
          {current?.label ?? value}
        </span>
        {badge && <span style={{ marginLeft: "auto", display: "inline-flex", alignItems: "center", alignSelf: "center", flexShrink: 0 }}>{badge}</span>}
        <LuChevronDown size={16} color={theme.color.textMuted} style={{ flexShrink: 0, transform: open ? "rotate(180deg)" : undefined }} />
        </div>
      </Focusable>
      {open && <Focusable role="radiogroup" aria-label={label} onCancel={(event) => { event.stopPropagation(); close(); }} flow-children="column" style={{ display: "flex", flexDirection: "column" }}>
        {options.map((option, index) => {
          const select = () => { if (!disabled) { close(); onChange(option.value); } };
          return <Focusable key={option.value} ref={index === selectedIndex ? selectedOption : undefined} role="radio" aria-description={option.description} aria-checked={option.value === value} aria-disabled={disabled}
            onActivate={select} onClick={select}
            style={{ width: "100%", minWidth: 0, cursor: "pointer" }}>
            <div style={{ boxSizing: "border-box", width: "100%", display: "flex", alignItems: "flex-start", gap: theme.space.xs, padding: `${theme.space.sm}px ${theme.space.md}px`,
              borderTop: `1px solid ${theme.color.hairline}`, color: theme.color.textPrimary, fontSize: theme.font.body, whiteSpace: "normal", cursor: "pointer" }}>
            <span style={{ width: 16, flexShrink: 0, display: "flex", paddingTop: 2 }}>{option.value === value && <LuCheck size={14} />}</span>
            <span style={{ minWidth: 0, flex: 1, display: "flex", flexDirection: "column", gap: 4, overflowWrap: "anywhere", lineHeight: 1.35 }}>
              {option.label}
              {option.caption && <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{option.caption}</span>}
            </span>
            </div>
          </Focusable>;
        })}
      </Focusable>}
    </Focusable>
  );
}

/** A card note led by an icon, never a colour dot. */
export const Notice: FC<{ icon: ReactNode; children: ReactNode; tone?: "warn" | "danger" }> = ({ icon, children, tone }) => (
  <div style={{
    ...theme.card, padding: `${theme.space.sm + 2}px ${theme.space.md}px`, display: "flex", alignItems: "flex-start", gap: theme.space.sm,
    fontSize: theme.font.caption + 1, lineHeight: 1.35,
    color: tone === "danger" ? theme.color.danger : tone === "warn" ? theme.color.warn : theme.color.textMuted,
  }}>
    <span style={{ display: "inline-flex", flexShrink: 0, marginTop: 1 }}>{icon}</span>
    <span style={{ flex: 1 }}>{children}</span>
  </div>
);

export const ListCard: FC<{ children: ReactNode }> = ({ children }) => (
  <Focusable flow-children="column" style={{ ...theme.card, padding: 0, display: "flex", flexDirection: "column" }}>
    {children}
  </Focusable>
);

const Switch: FC<{ on: boolean }> = ({ on }) => (
  <span style={{
    width: 38, height: 22, borderRadius: 20, position: "relative", flexShrink: 0,
    background: on ? theme.color.accent : "rgba(255,255,255,0.14)",
  }}>
    <span style={{
      position: "absolute", top: 2, [on ? "right" : "left"]: 2, width: 18, height: 18, borderRadius: "50%",
      background: on ? theme.color.onAccent : "rgba(255,255,255,0.55)",
    }} />
  </span>
);

/** One line of a ListCard: a switch, a value, or a chevron that opens something. */
export const ListRow: FC<{
  label: string;
  onPress?: () => void;
  detail?: ReactNode;
  caption?: string;
  wrapTitle?: boolean;
  on?: boolean;
  chevron?: boolean;
  danger?: boolean;
  busy?: boolean;
  /** A spinner on a row that still takes presses (a wait that can be cancelled). */
  spinner?: boolean;
  disabled?: boolean;
  first?: boolean;
  rowRef?: Ref<HTMLDivElement>;
}> = ({ label, onPress, detail, caption, wrapTitle, on, chevron, danger, busy, spinner, disabled, first, rowRef }) => {
  const press = onPress ? () => { if (!disabled && !busy) onPress(); } : undefined;
  return (
    <Focusable
      ref={rowRef}
      role={on === undefined ? undefined : "switch"}
      aria-checked={on}
      onActivate={press}
      onClick={press}
      style={{
        display: "flex", alignItems: "center", gap: theme.space.sm,
        ...(wrapTitle && { flexWrap: "wrap", rowGap: 2 }), padding: `${theme.space.sm + 3}px ${theme.space.md}px`,
        borderTop: first ? "none" : `1px solid ${theme.color.hairline}`, opacity: disabled ? 0.45 : 1, cursor: "pointer",
      }}
    >
      <span style={wrapTitle ? { display: "contents" } : { flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
        <span style={{ ...(wrapTitle && { maxWidth: "100%", overflowWrap: "anywhere" }), fontSize: theme.font.body, color: danger ? theme.color.danger : theme.color.textPrimary, fontWeight: danger ? 600 : 400 }}>{label}</span>
        {caption && <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted,
          ...(wrapTitle && { order: 1, flexBasis: "100%", minWidth: 0, display: "-webkit-box", WebkitBoxOrient: "vertical", WebkitLineClamp: 2,
            overflow: "hidden", overflowWrap: "anywhere", whiteSpace: "normal" }),
        }}>{caption}</span>}
      </span>
      {(busy || spinner) && <Spinner size={12} />}
      {detail !== undefined && <span style={{ ...(wrapTitle && { marginLeft: "auto" }), fontSize: theme.font.caption + 1, color: theme.color.textMuted, textAlign: "right" }}>{detail}</span>}
      {on !== undefined && <Switch on={on} />}
      {chevron && <LuChevronRight size={16} color={theme.color.textMuted} />}
    </Focusable>
  );
};

export const Fold: FC<{ label: string; open: boolean; onToggle: () => void }> = ({ label, open, onToggle }) => (
  <Focusable
    data-pdc-part="disclosure"
    aria-expanded={open}
    onActivate={onToggle}
    onClick={onToggle}
    style={{
      ...theme.card, padding: `${theme.space.sm + 3}px ${theme.space.md}px`, display: "flex", alignItems: "center",
      fontSize: theme.font.body, color: theme.color.textMuted, cursor: "pointer",
    }}
  >
    <span style={{ flex: 1 }}>{label}</span>
    {open ? <LuChevronDown size={16} /> : <LuChevronRight size={16} />}
  </Focusable>
);
