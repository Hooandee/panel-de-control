import { FC } from "react";
import { PanelSectionRow, SliderField } from "@decky/ui";

import type { PowerDraw, TdpScope, TdpState } from "../api";
import { useI18n } from "../i18n";
import { wattsRange } from "../tdp/extraZone";
import { ownershipMessage, powerIsNotPanels } from "../tdp/ownership";
import { Loading } from "./Loading";
import { TdpMonitorNotice } from "./TdpMonitorNotice";
import { TdpOwnershipStatus } from "./TdpOwnershipStatus";

interface Props {
  tdp: TdpState | null;
  scope: TdpScope;
  power: PowerDraw | null;
  onWatts: (watts: number) => void;
  monitorOnly: boolean;
  steamControlled: boolean;
  onReactivate: () => void | Promise<boolean | void>;
}

const DISABLED_OPACITY = 0.45;

// Only the sustained-limit slider of the TDP section, for custom views.
export const TdpWattsControl: FC<Props> = ({ tdp, scope, power, onWatts, monitorOnly, steamControlled, onReactivate }) => {
  const { t } = useI18n();
  if (!tdp) return <Loading />;
  if (!tdp.supported) return null;
  const { requestMin, sliderMax } = wattsRange(tdp);
  const stored = scope === "global" ? tdp.global_watts : tdp.watts;
  const auto = !monitorOnly && (power?.auto_tdp ?? false);
  const inUse = power?.applied ?? tdp.applied_w;
  const shown = monitorOnly ? inUse : auto ? (power?.setpoint ?? stored) : stored;
  const locked = monitorOnly || auto;
  return (
    <>
      {monitorOnly && (
        <PanelSectionRow>
          <TdpMonitorNotice steam={steamControlled} onReactivate={onReactivate} />
        </PanelSectionRow>
      )}
      {shown !== null && <PanelSectionRow>
        <div style={locked ? { opacity: DISABLED_OPACITY } : undefined}>
          <SliderField
            label={t("customize.block.tdpWatts")}
            value={monitorOnly ? shown : Math.min(shown, sliderMax)}
            min={monitorOnly ? Math.min(requestMin, shown) : requestMin}
            max={monitorOnly ? Math.max(sliderMax, shown) : sliderMax}
            step={1}
            showValue
            disabled={locked}
            onChange={onWatts}
          />
        </div>
      </PanelSectionRow>}
      {!monitorOnly && powerIsNotPanels(tdp.ownership) && ownershipMessage(tdp.ownership) && (
        <PanelSectionRow>
          <TdpOwnershipStatus ownership={tdp.ownership} unit={tdp.unit} />
        </PanelSectionRow>
      )}
    </>
  );
};
