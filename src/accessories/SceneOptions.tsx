import { DialogButton, Focusable, ToggleField } from "@decky/ui";
import { LuMapPin, LuPause, LuPlay, LuRotateCcw } from "react-icons/lu";
import { FC } from "react";

import { accessoryEvent } from "../api";
import { useI18n } from "../i18n";
import { theme } from "../theme";
import { OptionSwatch, Segmented } from "./parts";
import { openCityModal } from "./CityModal";
import { PetCare } from "./PetCare";

export const SCENE_THEMES: { id: string; from: string; to: string }[] = [
  { id: "aurora", from: "#b078ff", to: "#40dcff" },
  { id: "sunset", from: "#ff963c", to: "#ff4678" },
  { id: "mint", from: "#5af0aa", to: "#3caaff" },
  { id: "mono", from: "#ebe8fa", to: "#c8c4e1" },
  { id: "ledbar", from: "#ff71ce", to: "#01cdfe" },
];

const SpeedrunControls: FC<{ paused: boolean; onChanged?: () => void }> = ({ paused, onChanged }) => {
  const { t } = useI18n();
  const send = (action: string) => void accessoryEvent("speedrun", { action }).then(() => onChanged?.()).catch(() => undefined);
  const button = { flex: 1, minWidth: 0, display: "flex", alignItems: "center", justifyContent: "center", gap: 6, fontWeight: 700,
    padding: "8px 4px", whiteSpace: "normal", lineHeight: 1.2 } as const;
  return (
    <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.xs }}>
      <DialogButton style={button} onClick={() => send("reset")}>
        <LuRotateCcw /> {t("accessories.speedrun.reset")}
      </DialogButton>
      <DialogButton style={button} onClick={() => send(paused ? "resume" : "pause")}>
        {paused ? <LuPlay /> : <LuPause />} {t(paused ? "accessories.speedrun.resume" : "accessories.speedrun.pause")}
      </DialogButton>
    </Focusable>
  );
};

export const SceneOptions: FC<{
  options: string[];
  values: Record<string, unknown>;
  onChange: (values: Record<string, unknown>) => void;
  speedrunPaused?: boolean;
  onRunChanged?: () => void;
}> = ({ options, values, onChange, speedrunPaused = false, onRunChanged }) => {
  const { t } = useI18n();
  if (!options.length) return null;
  const current = typeof values.theme === "string" ? values.theme : "aurora";
  return (
    <div style={{ ...theme.card, padding: `${theme.space.sm}px ${theme.space.md}px`, display: "flex", flexDirection: "column", gap: theme.space.xs }}>
      {options.includes("care") && <PetCare />}
      {options.includes("run") && <SpeedrunControls paused={speedrunPaused} onChanged={onRunChanged} />}
      {options.includes("theme") && (
        <Focusable flow-children="row" style={{ display: "flex", gap: 4 }}>
          {SCENE_THEMES.map((swatch) => (
            <OptionSwatch key={swatch.id} label={t(`accessories.theme.${swatch.id}`)} selected={current === swatch.id}
              mark={{ background: `linear-gradient(135deg, ${swatch.from}, ${swatch.to})` }} glow={swatch.from}
              onPick={() => onChange({ ...values, theme: swatch.id })} />
          ))}
        </Focusable>
      )}
      {options.includes("city") && (
        // A fixed label: the text turns into the city's name while the dialog is open, and focus
        // comes back to this button by its label.
        <DialogButton onClick={() => openCityModal((city) => onChange({ ...values, city }))} aria-label={t("accessories.city.pick")}
          style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: theme.space.sm }}>
          <LuMapPin size={15} />
          {typeof (values.city as { name?: string } | undefined)?.name === "string"
            ? (values.city as { name: string }).name
            : t("accessories.city.pick")}
        </DialogButton>
      )}
      {options.includes("style") && (
        <Segmented values={["icon", "sky"]} current={values.style === "sky" ? "sky" : "icon"} labelPrefix="accessories.style"
          onPick={(style) => onChange({ ...values, style })} />
      )}
      {options.includes("layout") && (
        <Segmented values={["full", "side"]} current={values.layout === "side" ? "side" : "full"} labelPrefix="accessories.layout"
          onPick={(layout) => onChange({ ...values, layout })} />
      )}
      {options.includes("hour12") && (
        <ToggleField label={t("accessories.hour12")} checked={values.hour12 === true}
          onChange={(on) => onChange({ ...values, hour12: on })} bottomSeparator="none" />
      )}
    </div>
  );
};
