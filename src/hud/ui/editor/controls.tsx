import { DialogButton, Focusable } from "@decky/ui";
import { CSSProperties, FC, ReactNode } from "react";

import { theme } from "../../../theme";

const chip = (active: boolean, disabled?: boolean): CSSProperties => ({
  minWidth: 0, width: "auto", padding: "6px 10px", fontSize: 13, lineHeight: 1.2, borderRadius: 8,
  background: active ? theme.color.accent : "rgba(255,255,255,0.07)",
  color: active ? "#0b0d12" : disabled ? "rgba(255,255,255,0.35)" : "#ffffff",
  fontWeight: active ? 700 : 500, flex: "0 0 auto",
});

export const Chip: FC<{ active?: boolean; disabled?: boolean; label?: string; onPress: () => void; children: ReactNode; style?: CSSProperties }> = ({ active = false, disabled, label, onPress, children, style }) => (
  <DialogButton aria-label={label} disabled={disabled} onClick={onPress} style={{ ...chip(active, disabled), ...style }}>{children}</DialogButton>
);

export const Field: FC<{ label: string; children: ReactNode }> = ({ label, children }) => (
  <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
    <div style={{ fontSize: 11, textTransform: "uppercase", letterSpacing: "0.06em", color: theme.color.textMuted }}>{label}</div>
    <Focusable flow-children="row" style={{ display: "flex", flexWrap: "wrap", gap: 4, alignItems: "center" }}>{children}</Focusable>
  </div>
);

export function Segmented<T extends string>({ value, options, onChange }: { value: T; options: { id: T; label: ReactNode }[]; onChange: (id: T) => void }) {
  return <>{options.map((option) => <Chip key={option.id} active={option.id === value} onPress={() => onChange(option.id)}>{option.label}</Chip>)}</>;
}

export const Stepper: FC<{ value: string; onMinus: () => void; onPlus: () => void; minusLabel?: string; plusLabel?: string }> = ({ value, onMinus, onPlus, minusLabel, plusLabel }) => (
  <>
    <Chip label={minusLabel} onPress={onMinus}>−</Chip>
    <span style={{ minWidth: 44, textAlign: "center", fontVariantNumeric: "tabular-nums", fontSize: 13 }}>{value}</span>
    <Chip label={plusLabel} onPress={onPlus}>+</Chip>
  </>
);

export const Swatches: FC<{ value: string | undefined; colors: { value: string | undefined; label: string; preview?: string }[]; onChange: (color: string | undefined) => void }> = ({ value, colors, onChange }) => (
  <>
    {colors.map((color) => (
      <DialogButton
        key={color.label}
        aria-label={color.label}
        onClick={() => onChange(color.value)}
        style={{
          minWidth: 0, width: 26, height: 26, padding: 0, borderRadius: 13, flex: "0 0 auto",
          background: color.preview ?? color.value ?? "transparent",
          border: `2px solid ${color.value === value ? "#ffffff" : "rgba(255,255,255,0.18)"}`,
        }}
      />
    ))}
  </>
);
