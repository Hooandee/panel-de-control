import { DialogButton, Focusable, PanelSectionRow, type SingleDropdownOption } from "@decky/ui";
import { CSSProperties, FC, useState } from "react";
import { LuMapPin } from "react-icons/lu";

import type { WeatherCity } from "../api";
import { useLive } from "../components/editor";
import { FocusReturningDropdown } from "../components/FocusReturningDropdown";
import { Loading } from "../components/Loading";
import { useI18n } from "../i18n";
import { theme } from "../theme";
import { openCityModal } from "./CityModal";

/** A list cut into rows of `size`, for the chips and buttons laid out as equal rows. */
export const chunk = <T,>(list: readonly T[], size: number): T[][] =>
  Array.from({ length: Math.ceil(list.length / size) }, (_, i) => list.slice(i * size, i * size + size));

/** While the backend has not answered: the spinner, or the one line that says it did not. */
export const AccessoryLoading: FC<{ failed: boolean }> = ({ failed }) => {
  const { t } = useI18n();
  return (
    <PanelSectionRow>
      {failed
        ? <span style={{ fontSize: theme.font.caption, color: theme.color.warn }}>{t("accessories.loadFailed")}</span>
        : <Loading />}
    </PanelSectionRow>
  );
};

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

/**
 * One choice among a few, as a row of equal buttons: which plate the section is showing, how a
 * scene is laid out, which clock face the Standby look wears.
 */
export const Segmented: FC<{ values: readonly string[]; current: string; labelPrefix: string; onPick: (value: string) => void }> = ({
  values, current, labelPrefix, onPick,
}) => {
  const { t } = useI18n();
  return (
    <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.xs }}>
      {values.map((value) => {
        const selected = current === value;
        const choose = () => onPick(value);
        return (
          <DialogButton key={value} onClick={choose} aria-pressed={selected}
            style={{ flex: 1, minWidth: 0, padding: "8px 4px", fontSize: theme.font.body, fontWeight: 700, whiteSpace: "normal", lineHeight: 1.2,
              background: selected ? theme.color.accent : theme.accessory.done,
              color: selected ? theme.color.onAccent : theme.color.textPrimary }}>
            {t(`${labelPrefix}.${value}`)}
          </DialogButton>
        );
      })}
    </Focusable>
  );
};

/**
 * One of a handful of looks, shown as the mark it paints with and its name underneath: the colour
 * of a Pixel scene, the paper and ink of an E-INK page.
 */
export const OptionSwatch: FC<{ label: string; mark: CSSProperties; selected: boolean; glow?: string; onPick: () => void }> = ({
  label, mark, selected, glow, onPick,
}) => {
  const [focused, setFocused] = useState(false);
  const pick = useLive(onPick);
  return (
    <Focusable
      onActivate={pick}
      onClick={pick}
      onGamepadFocus={() => setFocused(true)}
      onGamepadBlur={() => setFocused(false)}
      aria-label={label}
      style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 5, flex: "1 1 0", minWidth: 0, padding: "6px 0",
        borderRadius: theme.shape.container, background: focused ? theme.accessory.focus : "transparent" }}
    >
      <span style={{
        width: 26, height: 26, borderRadius: theme.shape.round, ...mark,
        boxShadow: selected
          ? `0 0 0 2px ${theme.color.surfaceRaised}, 0 0 0 4px ${theme.color.accent}${glow ? `, 0 0 12px ${glow}88` : ""}`
          : glow ? `0 0 8px ${glow}44` : `inset 0 0 0 1px ${theme.color.outline}`,
        transform: focused ? "scale(1.1)" : "scale(1)", transition: "transform 120ms ease, box-shadow 160ms ease",
      }} />
      <span style={{ fontSize: 10, fontWeight: 650, lineHeight: 1.15, textAlign: "center", color: selected ? theme.color.textPrimary : theme.color.textMuted }}>
        {label}
      </span>
    </Focusable>
  );
};

/**
 * The city a page takes its weather from. A fixed label: the text turns into the city's name while
 * the dialog is open, and focus comes back to this button by that label.
 */
export const CityButton: FC<{ city: string | null; onPick: (city: WeatherCity) => void }> = ({ city, onPick }) => {
  const { t } = useI18n();
  return (
    <DialogButton onClick={() => openCityModal(onPick)} aria-label={t("accessories.city.pick")}
      style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: theme.space.sm }}>
      <LuMapPin size={15} />
      {city ?? t("accessories.city.pick")}
    </DialogButton>
  );
};

export const SectionLabel: FC<{ children: string }> = ({ children }) => (
  <span style={{ fontSize: theme.font.caption, fontWeight: 700, color: theme.color.textMuted, textTransform: "uppercase", letterSpacing: 0.8 }}>
    {children}
  </span>
);
