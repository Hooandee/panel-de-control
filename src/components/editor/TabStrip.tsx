import { Focusable } from "@decky/ui";
import { ReactNode } from "react";

import { theme } from "../../theme";
import { useEditorMetrics } from "./metrics";

export interface TabOption<T extends string> { value: T; label: string; /** Kept for callers; tabs are words only. */ icon?: ReactNode }

/** Tabs as equal cells of words only, the chosen one in the accent over a straight bar (square ends: a rounded cell bends it), as a console page's tab bar. Names wrap rather than cut. */
export function TabStrip<T extends string>({ options, value, onChange }: { options: TabOption<T>[]; value: T; onChange: (value: T) => void }) {
  const f = theme.ev.frame(useEditorMetrics());
  return (
    <Focusable flow-children="row" style={{ display: "grid", gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))`, flex: "0 0 auto", boxShadow: `inset 0 -1px 0 ${theme.ev.hairline}` }}>
      {options.map((option) => {
        const active = option.value === value;
        const pick = () => onChange(option.value);
        return (
          <Focusable key={option.value} noFocusRing className={`pdc-ed-focusable pdc-ed-tab${active ? " pdc-ed-on" : ""}`} onActivate={pick} onClick={pick} role="tab" aria-selected={active} aria-label={option.label}
            style={{ display: "flex", alignItems: "center", justifyContent: "center", minWidth: 0, minHeight: f.tab, borderRadius: 0, boxSizing: "border-box", padding: `0 ${theme.space.xs}px`,
              cursor: "pointer", fontSize: theme.ev.fontBody, lineHeight: 1.15, whiteSpace: "normal", textAlign: "center", color: active ? theme.ev.accent : theme.ev.text,
              boxShadow: active ? `inset 0 calc(-2 * ${f.stroke}) 0 ${theme.ev.accent}` : undefined }}>
            {option.label}
          </Focusable>
        );
      })}
    </Focusable>
  );
}
