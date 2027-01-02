import type { FC } from "react";
import { PanelSectionRow, ToggleField } from "@decky/ui";
import { LuRocket } from "react-icons/lu";

import { useI18n } from "../i18n";
import { theme } from "../theme";
import { isLevelUnit } from "../tdp/unit";
import { changePowerTabs, usePowerTarget } from "./powerTarget";
import { setChargerMaximum } from "./tabsApi";

/** The most the machine allows for as long as it is plugged in. */
export const ChargerMaximumCard: FC = () => {
  const { t } = useI18n();
  const { state, tab, scope, game, values } = usePowerTarget();
  if (!state?.has_battery || !state.tdp_supported || tab !== "charger" || state.charger_maximum === null || !values) return null;
  const appid = scope === "game" ? game?.appid ?? null : null;
  const most = isLevelUnit(state.unit) ? t("tdp.level.value", { level: state.charger_maximum }) : `${state.charger_maximum} W`;
  return (
    <PanelSectionRow>
      <div style={{ ...theme.card, padding: theme.space.md, overflow: "hidden" }}>
        <ToggleField
          label={<span style={{ display: "inline-flex", alignItems: "center", gap: theme.space.xs }}><LuRocket size={16} color={theme.color.charger} /> BOOST</span>}
          description={t("power.maximum.desc", { most })}
          checked={values.tdp.maximum}
          onChange={(enabled) => void changePowerTabs(() => setChargerMaximum(enabled, appid ? "game" : "global", appid))}
          bottomSeparator="none"
        />
      </div>
    </PanelSectionRow>
  );
};
