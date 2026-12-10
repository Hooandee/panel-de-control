import { Focusable, NavEntryPositionPreferences } from "@decky/ui";
import { KeyboardEvent, ReactNode } from "react";
import { LuMinus, LuPlus } from "react-icons/lu";

import { theme } from "../../theme";
import { IconButton } from "./parts";

const decimals = (n: number) => (String(n).split(".")[1] ?? "").length;

/** Snaps to the step grid anchored at `min` and clamps, free of float noise (0.1 + 0.2). */
export function stepValue(value: number, delta: number, { min, max, step }: { min: number; max: number; step: number }): number {
  const places = Math.max(decimals(step), decimals(min), decimals(value));
  const next = Number((value + delta * step).toFixed(places));
  return Math.min(max, Math.max(min, next));
}

/**
 * − value + with limits (vector glyphs: the text minus and plus sit on different baselines). Both buttons are gamepad stops (A presses, d-pad left/right moves between
 * them, entering always at −); left/right arrow keys step it too. At a limit the button stays focusable and only dims.
 */
export function Stepper({ value, onChange, min, max, step = 1, format, decrementLabel, incrementLabel, label }: {
  value: number;
  onChange: (value: number) => void;
  min: number;
  max: number;
  step?: number;
  format?: (value: number) => ReactNode;
  decrementLabel: string;
  incrementLabel: string;
  /** Accessible name of the value. */
  label?: string;
}) {
  const range = { min, max, step };
  const move = (delta: number) => {
    const next = stepValue(value, delta, range);
    if (next !== value) onChange(next);
  };
  const onKeyDown = (event: KeyboardEvent) => {
    const delta = event.key === "ArrowLeft" ? -1 : event.key === "ArrowRight" ? 1 : 0;
    if (!delta) return;
    event.preventDefault();
    move(delta);
  };
  return (
    <Focusable flow-children="row" navEntryPreferPosition={NavEntryPositionPreferences.FIRST} onKeyDown={onKeyDown} style={{ display: "flex", alignItems: "center", gap: theme.space.xs }}>
      <IconButton label={decrementLabel} onPress={() => move(-1)} disabled={value <= min}><LuMinus /></IconButton>
      <span role="spinbutton" aria-label={label} aria-valuenow={value} aria-valuemin={min} aria-valuemax={max}
        style={{ flex: 1, minWidth: 44, textAlign: "center", fontVariantNumeric: "tabular-nums", fontSize: theme.ev.fontBody, color: theme.ev.text }}>
        {format ? format(value) : value}
      </span>
      <IconButton label={incrementLabel} onPress={() => move(1)} disabled={value >= max}><LuPlus /></IconButton>
    </Focusable>
  );
}
