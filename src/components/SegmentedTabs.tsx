import { Focusable } from "@decky/ui";

import { theme } from "../theme";

export function SegmentedTabs<T extends string>({ label, tabs, value, onChange, large = false }: {
  label: string;
  tabs: readonly { value: T; label: string; detail?: string }[];
  value: T;
  onChange: (value: T) => void;
  /** Body size, for full-screen views. */
  large?: boolean;
}) {
  return (
    <Focusable
      role="tablist"
      aria-label={label}
      flow-children="row"
      style={{
        display: "grid",
        gridTemplateColumns: `repeat(${tabs.length}, 1fr)`,
        gap: 3,
        padding: 3,
        borderRadius: theme.shape.track(3),
        background: "rgba(255,255,255,0.05)",
      }}
    >
      {tabs.map((tab) => {
        const active = tab.value === value;
        return (
          <Focusable
            key={tab.value}
            role="tab"
            aria-selected={active}
            onActivate={() => onChange(tab.value)}
            onClick={() => onChange(tab.value)}
            style={{
              fontSize: large ? theme.font.body : theme.font.caption,
              textAlign: "center",
              padding: "7px 2px",
              borderRadius: theme.shape.control,
              lineHeight: 1.2,
              cursor: "pointer",
              color: active ? theme.color.textPrimary : theme.color.textMuted,
              fontWeight: active ? 600 : 400,
              background: active ? "rgba(255,255,255,0.1)" : "transparent",
              boxShadow: active ? `inset 0 0 0 1px ${theme.color.hairline}` : "none",
            }}
          >
            {tab.label}
            {tab.detail ? <span style={{ marginLeft: 6, fontSize: theme.font.caption, opacity: 0.8 }}>{tab.detail}</span> : null}
          </Focusable>
        );
      })}
    </Focusable>
  );
}
