import { Focusable } from "@decky/ui";
import { ReactNode } from "react";

import { theme } from "../../theme";

export interface TabOption<T extends string> { value: T; label: string; icon: ReactNode }

/** Tabs as equal cells, the icon over the full name, the chosen one underlined; the strip takes the width it is given and the names wrap rather than cut. */
export function TabStrip<T extends string>({ options, value, onChange }: { options: TabOption<T>[]; value: T; onChange: (value: T) => void }) {
  return (
    <Focusable flow-children="row" style={{ display: "grid", gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))`, flex: "0 0 auto", boxShadow: `inset 0 -1px 0 ${theme.ev.hairline}` }}>
      {options.map((option) => {
        const active = option.value === value;
        const pick = () => onChange(option.value);
        return (
          <Focusable key={option.value} className={`pdc-ed-focusable pdc-ed-tab${active ? " pdc-ed-on" : ""}`} onActivate={pick} onClick={pick} role="tab" aria-selected={active} aria-label={option.label}
            style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 2, minWidth: 0, padding: `${theme.space.xs + 1}px 2px ${theme.space.sm}px`,
              cursor: "pointer", fontSize: theme.ev.fontCaption, lineHeight: 1.15, fontWeight: active ? 700 : 500, whiteSpace: "normal", textAlign: "center",
              color: active ? theme.ev.text : theme.ev.textMuted }}>
            <span style={{ display: "flex", fontSize: theme.ev.plus(theme.ev.fontBody, 4), color: active ? theme.ev.accent : "inherit" }}>{option.icon}</span>
            <span>{option.label}</span>
          </Focusable>
        );
      })}
    </Focusable>
  );
}
