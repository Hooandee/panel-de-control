import { ToggleField } from "@decky/ui";
import { useI18n } from "../i18n";
import { useAdaptiveBrightness } from "../system/useAdaptiveBrightness";

export function AdaptiveBrightness() {
  const { t } = useI18n();
  const { available, enabled, setEnabled } = useAdaptiveBrightness();
  if (!available || typeof enabled !== "boolean") return null;
  return (
    <ToggleField
      label={t("system.adaptiveBrightness")}
      description={t("system.adaptiveBrightness.desc")}
      checked={enabled}
      onChange={setEnabled}
      bottomSeparator="none"
    />
  );
}
