import type { SingleDropdownOption } from "@decky/ui";
import { FC } from "react";

import { FocusReturningDropdown } from "../components/FocusReturningDropdown";
import { theme } from "../theme";

/** A setting whose explanation sits under its name and whose choices open full width below both,
 *  so long labels and options are never squeezed side by side in the quick access menu. */
export const SettingDropdown: FC<{
  id: string;
  label: string;
  description: string;
  options: SingleDropdownOption[];
  selected: unknown;
  onChange: (option: SingleDropdownOption) => void;
}> = ({ id, label, description, options, selected, onChange }) => (
  <FocusReturningDropdown controlId={id} layout="below" childrenContainerWidth="max" menuLabel={label} rgOptions={options}
    selectedOption={selected} onChange={onChange}
    label={(
      <div style={{ display: "flex", flexDirection: "column", gap: theme.space.xs, paddingBottom: theme.space.xs }}>
        <span>{label}</span>
        <span style={{ fontSize: theme.font.caption, fontWeight: 400, color: theme.color.textMuted, lineHeight: 1.35 }}>{description}</span>
      </div>
    )} />
);

export type StatusTone = "ok" | "live" | "warn" | "muted";

/** A faceplate's state beside its name: a dot in the tone and a short label. */
export const StatusPill: FC<{ tone: StatusTone; label: string }> = ({ tone, label }) => {
  const colour = tone === "ok" || tone === "live" ? theme.color.ok : tone === "warn" ? theme.color.warn : theme.color.textMuted;
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "3px 9px", borderRadius: theme.shape.chip,
      background: "rgba(255,255,255,0.06)", fontSize: theme.font.caption, fontWeight: 650, color: theme.color.textPrimary, whiteSpace: "nowrap" }}>
      <span style={{ width: 7, height: 7, borderRadius: theme.shape.round, background: colour, boxShadow: tone === "live" ? `0 0 8px ${colour}` : "none" }} />
      {label}
    </span>
  );
};

export const SectionLabel: FC<{ children: string }> = ({ children }) => (
  <span style={{ fontSize: theme.font.caption, fontWeight: 700, color: theme.color.textMuted, textTransform: "uppercase", letterSpacing: 0.8 }}>
    {children}
  </span>
);
