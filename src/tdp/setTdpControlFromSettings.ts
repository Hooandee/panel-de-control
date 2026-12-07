import { toaster } from "@decky/api";

import { setModuleDisabled } from "../customize/modules";

export async function setTdpControlFromSettings(
  enabled: boolean,
  t: (key: string) => string,
): Promise<void> {
  const confirmed = await setModuleDisabled("power", !enabled);
  if (enabled && !confirmed) {
    toaster.toast({ title: t("settings.tdpcontrol"), body: t("tdp.monitor.reactivateFailed") });
  }
}
