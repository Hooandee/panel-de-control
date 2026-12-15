import { Focusable } from "@decky/ui";
import { ReactNode } from "react";

import { theme } from "../../theme";

export interface SegmentedOption<T extends string> {
  value: T;
  label: ReactNode;
  /** Accessible name when `label` is an icon. */
  ariaLabel?: string;
}

/** One choice out of a few, as a row of equal cells, the chosen one filled (never underlined: that is a tab). The d-pad moves along the row. */
export function Segmented<T extends string>({ options, value, onChange, disabled = false }: {
  options: SegmentedOption<T>[];
  value: T | null;
  onChange: (value: T) => void;
  disabled?: boolean;
}) {
  return (
    <Focusable flow-children="row" style={{ display: "grid", gridTemplateColumns: `repeat(${options.length}, 1fr)`, gap: theme.space.xs }}>
      {options.map((option) => {
        const active = option.value === value;
        const pick = () => { if (!disabled) onChange(option.value); };
        return (
          <Focusable key={option.value} noFocusRing className={`pdc-ed-focusable${active ? " pdc-ed-on" : ""}`} onActivate={pick} onClick={pick} role="radio" aria-checked={active} aria-label={option.ariaLabel}
            style={{ display: "flex", alignItems: "center", justifyContent: "center", minWidth: 0, opacity: disabled ? 0.45 : 1, padding: `${theme.space.sm}px ${theme.space.xs}px`, cursor: "pointer",
              borderRadius: theme.ev.radiusSm, background: active ? theme.ev.selectedFill : "transparent", color: active ? theme.ev.selectedText : theme.ev.text, fontSize: theme.ev.fontCaption, lineHeight: 1.2 }}>
            {option.label}
          </Focusable>
        );
      })}
    </Focusable>
  );
}
