import { Focusable } from "@decky/ui";
import { ReactNode } from "react";

import { theme } from "../../theme";
import { segmentGroupStyle, segmentItemStyle } from "../segmented";
import { useEditorMetrics } from "./metrics";

export interface TabOption<T extends string> { value: T; label: string; icon: ReactNode }

/** Tabs as equal cells, the icon over the full name; the strip takes the width it is given and the names wrap rather than cut. */
export function TabStrip<T extends string>({ options, value, onChange }: { options: TabOption<T>[]; value: T; onChange: (value: T) => void }) {
  const m = useEditorMetrics();
  return (
    <Focusable flow-children="row" style={{ ...segmentGroupStyle, display: "grid", gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))`, gap: theme.space.xs, flex: "0 0 auto" }}>
      {options.map((option) => {
        const active = option.value === value;
        const pick = () => onChange(option.value);
        return (
          <Focusable key={option.value} onActivate={pick} onClick={pick} role="tab" aria-selected={active} aria-label={option.label}
            style={{ ...segmentItemStyle(active), flexDirection: "column", gap: 2, minWidth: 0, padding: `${theme.space.xs + 1}px 2px`, fontSize: m.caption, lineHeight: 1.15,
              whiteSpace: "normal", textAlign: "center", overflow: "visible", textOverflow: "clip" }}>
            <span style={{ display: "flex", fontSize: m.body + 4 }}>{option.icon}</span>
            <span>{option.label}</span>
          </Focusable>
        );
      })}
    </Focusable>
  );
}
