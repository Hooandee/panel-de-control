import { useEffect, useState } from "react";
import { ToggleField } from "@decky/ui";
import { productAnalyticsEnabled, productAnalyticsPendingDisable, setProductAnalytics } from "../api";
import { useI18n } from "../i18n";
import { applyAnalyticsPreference, saveAnalyticsPreference } from "../system/productAnalytics";
import { NoticeRow } from "./NoticeRow";

type Preference = boolean | "pendingDisable" | "unknown" | "enableFailed";

export function AnalyticsSetting() {
  const { t } = useI18n();
  const [state, setState] = useState<Preference>();
  const [busy, setBusy] = useState(false);

  const read = async () => {
    setBusy(true);
    try {
      const pending = await productAnalyticsPendingDisable();
      if (pending === true) {
        applyAnalyticsPreference(false);
        setState("pendingDisable");
      } else {
        const enabled = await productAnalyticsEnabled();
        if (pending !== false || typeof enabled !== "boolean") throw new Error();
        setState(enabled);
      }
    } catch {
      setState("unknown");
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => { void read(); }, []);

  const save = async (next: boolean) => {
    if (busy) return;
    setBusy(true);
    try {
      setState(await saveAnalyticsPreference(next, setProductAnalytics));
    } catch {
      setState(next ? "enableFailed" : "pendingDisable");
    } finally {
      setBusy(false);
    }
  };

  if (state === undefined) return null;
  const pending = state === "pendingDisable";
  return <>
    {state !== "unknown" && <ToggleField
      label={t("settings.analytics")}
      description={t("settings.analytics.desc")}
      checked={state === true}
      disabled={busy || pending}
      onChange={save}
      bottomSeparator="none"
    />}
    {typeof state !== "boolean" && <NoticeRow tone="danger" action={busy ? undefined : {
      label: t("load.retry"), onPress: pending ? () => save(false) : read,
    }}>
      {state === "unknown" ? `${t("settings.analytics")}: ${t("load.error")}`
        : pending ? t("settings.analytics.pendingDisable") : t("settings.analytics.error")}
    </NoticeRow>}
  </>;
}
