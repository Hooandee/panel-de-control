import { FC, useEffect, useState, useSyncExternalStore } from "react";

import { NoticeRow } from "../components/NoticeRow";
import { useI18n } from "../i18n";
import { analyticsConsent } from "../system/productAnalytics";
import { upscalerErrorCode } from "./errorCode";
import { watchLosslessBranch } from "./losslessBranch";
import { findDrift, type LosslessVersion } from "./losslessSwitch";
import { currentSwitch, SWITCH_ERRORS, switchStepText, switchVersion, VERSION_NAMES, watchSwitch } from "./losslessSwitchRunner";

/**
 * Says when installed games are set up for the Lossless Scaling version Steam no longer has, however that happened,
 * and moves them to the option for the branch Steam has. Steam itself is left alone: a branch picked in Steam's own
 * settings may be on purpose.
 */
export const LosslessDrift: FC<{ installed: (appid: string) => boolean; onChanged: () => void }> = ({ installed, onChanged }) => {
  const { t } = useI18n();
  const switching = useSyncExternalStore(watchSwitch, currentSwitch);
  const [drift, setDrift] = useState<{ to: LosslessVersion; count: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checks, setChecks] = useState(0);
  // Checked again after every switch, from this notice or from a game page, and when the branch changes in Steam.
  useEffect(() => watchLosslessBranch(() => setChecks((count) => count + 1)), []);
  useEffect(() => {
    if (switching) return;
    let alive = true;
    void findDrift(installed).then((next) => { if (alive) setDrift(next); }).catch(() => {});
    return () => { alive = false; };
  }, [switching, installed, checks]);
  if (!drift) return null;
  const fix = async () => {
    setError(null);
    try {
      await switchVersion(drift.to, undefined, null, analyticsConsent());
    } catch (failure) {
      setError(SWITCH_ERRORS[upscalerErrorCode(failure)] ?? "up.error.generic");
    }
    setChecks((count) => count + 1);
    onChanged();
  };
  return (
    <NoticeRow tone="warn" action={{ label: switching ? switchStepText(t, switching) : t("up.switch.driftFix", { name: VERSION_NAMES[drift.to] }), onPress: fix }}>
      {t("up.switch.drift", { count: String(drift.count) })}{error ? ` ${t(error)}` : ""}
    </NoticeRow>
  );
};
