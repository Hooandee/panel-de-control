import { Focusable } from "@decky/ui";
import { ReactNode } from "react";

import { theme } from "../../theme";
import { useEditorMetrics } from "./metrics";

export interface TabOption<T extends string> { value: T; label: string; icon: ReactNode }

/** Tabs as equal cells, the icon over the full name, the chosen one underlined; the strip takes the width it is given and the names wrap rather than cut. */
export function TabStrip<T extends string>({ options, value, onChange }: { options: TabOption<T>[]; value: T; onChange: (value: T) => void }) {
  const m = useEditorMetrics();
  return (
    <Focusable flow-children="row" style={{ display: "grid", gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))`, gap: theme.space.xs, flex: "0 0 auto", boxShadow: `inset 0 -1px 0 ${theme.color.hairline}` }}>
      {options.map((option) => {
        const active = option.value === value;
        const pick = () => onChange(option.value);
        return (
          <Focusable key={option.value} onActivate={pick} onClick={pick} role="tab" aria-selected={active} aria-label={option.label}
            style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 2, minWidth: 0, padding: `${theme.space.xs + 1}px 2px ${theme.space.sm}px`,
              borderRadius: theme.radius.sm, cursor: "pointer", fontSize: m.caption, lineHeight: 1.15, fontWeight: active ? 700 : 500, whiteSpace: "normal", textAlign: "center",
              color: active ? theme.color.textPrimary : theme.color.textMuted, boxShadow: active ? `inset 0 -2px 0 ${theme.color.accent}` : "none",
              transition: "color 140ms ease, box-shadow 140ms ease" }}>
            <span style={{ display: "flex", fontSize: m.body + 4, color: active ? theme.color.accent : "inherit", transition: "color 140ms ease" }}>{option.icon}</span>
            <span>{option.label}</span>
          </Focusable>
        );
      })}
    </Focusable>
  );
}
