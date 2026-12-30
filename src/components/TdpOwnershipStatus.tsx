import { FC } from "react";

import type { TdpOwnership, TdpState } from "../api";
import { useI18n } from "../i18n";
import { ownershipMessage } from "../tdp/ownership";
import { isLevelUnit } from "../tdp/unit";
import { theme } from "../theme";

export const TdpOwnershipStatus: FC<{
  ownership: TdpOwnership;
  onAc?: boolean;
  physicalMin?: number;
  unit?: TdpState["unit"];
}> = ({ ownership, onAc, physicalMin, unit }) => {
  const { t } = useI18n();
  const message = ownershipMessage(ownership, physicalMin, onAc);
  if (!message) return null;
  const inWatts = Object.keys(message.vars).length > 0;
  return (
    <div style={{ fontSize: theme.font.caption, color: message.warn ? theme.color.warn : theme.color.textMuted }}>
      {isLevelUnit(unit) && inWatts ? t("tdp.ownership.rejectedUnknown") : t(message.key, message.vars)}
    </div>
  );
};
