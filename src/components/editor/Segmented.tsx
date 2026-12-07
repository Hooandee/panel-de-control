import { Focusable } from "@decky/ui";
import { ReactNode } from "react";

import { theme } from "../../theme";
import { segmentGroupStyle, segmentItemStyle } from "../segmented";

export interface SegmentedOption<T extends string> {
  value: T;
  label: ReactNode;
  /** Accessible name when `label` is an icon. */
  ariaLabel?: string;
}

/** One choice out of a few, as a row of equal pills (the active one filled). The d-pad moves along the row. */
export function Segmented<T extends string>({ options, value, onChange, disabled = false }: {
  options: SegmentedOption<T>[];
  value: T | null;
  onChange: (value: T) => void;
  disabled?: boolean;
}) {
  return (
    <Focusable flow-children="row" style={{ ...segmentGroupStyle, display: "grid", gridTemplateColumns: `repeat(${options.length}, 1fr)` }}>
      {options.map((option) => {
        const active = option.value === value;
        const pick = () => { if (!disabled) onChange(option.value); };
        return (
          <Focusable key={option.value} onActivate={pick} onClick={pick} role="radio" aria-checked={active} aria-label={option.ariaLabel}
            style={{ ...segmentItemStyle(active), minWidth: 0, opacity: disabled ? 0.45 : 1, padding: `${theme.space.sm}px ${theme.space.xs}px`,
              fontSize: theme.font.caption, lineHeight: 1.2 }}>
            {option.label}
          </Focusable>
        );
      })}
    </Focusable>
  );
}
