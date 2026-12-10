import { Focusable, NavEntryPositionPreferences } from "@decky/ui";
import { ReactNode } from "react";

import { theme } from "../../theme";
import { useEditorMetrics } from "./metrics";

export interface SwatchOption {
  id: string;
  /** Any CSS background: a colour or a gradient. */
  color: string;
  label: string;
  /** Idle edge when the colour is too close to the background to see (a black swatch on a dark panel). */
  edge?: string;
}

/**
 * A colour list in rows of `columns`, each row its own focus group so the d-pad keeps its column.
 * `custom` appends a last entry (open a picker, enter a value) drawn with the editor's custom swatch.
 */
export function Swatches({ options, value, onChange, columns = 4, custom, align = false }: {
  options: SwatchOption[];
  value: string | null;
  onChange: (id: string) => void;
  columns?: number;
  custom?: { label: string; selected?: boolean; onPick: () => void; icon?: ReactNode };
  /** Keep every swatch the width of a full row: a short last row leaves its cells empty instead of stretching them. */
  align?: boolean;
}) {
  // Rows and columns keep the focus ring's room: a focused swatch grows and the theme's ring goes around it.
  const gap = `max(${theme.space.xs}px, ${theme.ev.frame(useEditorMetrics()).focusRoom})`;
  const cells: (SwatchOption | "custom")[] = custom ? [...options, "custom"] : options;
  const rows: (SwatchOption | "custom")[][] = [];
  for (let i = 0; i < cells.length; i += columns) rows.push(cells.slice(i, i + columns));
  const ring = (selected: boolean, edge?: string) => selected
    ? `0 0 0 2px ${theme.ev.surface}, 0 0 0 4px ${theme.ev.text}`
    : `inset 0 0 0 1px ${edge ?? theme.ev.hairline}`;
  return (
    <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap }}>
      {rows.map((row, r) => (
        <Focusable key={r} flow-children="row" navEntryPreferPosition={NavEntryPositionPreferences.MAINTAIN_X} style={{ display: "flex", gap }}>
          {row.map((cell) => {
            if (cell === "custom" && custom) {
              return (
                <Focusable key="custom" className="pdc-ed-swatch" onActivate={custom.onPick} onClick={custom.onPick} aria-label={custom.label}
                  style={{ flex: 1, height: 28, borderRadius: theme.ev.radiusSm, background: theme.editor.customSwatch, boxShadow: ring(!!custom.selected),
                    display: "flex", alignItems: "center", justifyContent: "center", color: theme.ev.onAccent }}>
                  {custom.icon ?? <span />}
                </Focusable>
              );
            }
            const option = cell as SwatchOption;
            const pick = () => onChange(option.id);
            return (
              <Focusable key={option.id} className="pdc-ed-swatch" onActivate={pick} onClick={pick} aria-label={option.label} aria-checked={option.id === value}
                style={{ flex: 1, height: 28, borderRadius: theme.ev.radiusSm, background: option.color, boxShadow: ring(option.id === value, option.edge) }}>
                <span />
              </Focusable>
            );
          })}
          {align && Array.from({ length: columns - row.length }, (_, i) => <span key={`pad${i}`} aria-hidden style={{ flex: 1 }} />)}
        </Focusable>
      ))}
    </Focusable>
  );
}
