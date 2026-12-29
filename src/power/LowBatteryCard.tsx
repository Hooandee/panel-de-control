import { type FC, type ReactNode, useEffect, useRef, useState } from "react";
import { Focusable, ToggleField } from "@decky/ui";
import { LuMinus, LuPlus } from "react-icons/lu";

import { QamAction } from "../components/QamAction";
import { useI18n } from "../i18n";
import { refocusWhenRemoved } from "../navigation/refocusWhenRemoved";
import { theme } from "../theme";
import { useDelayedWrites } from "./delayedWrites";
import { changePowerTabs, type PowerTarget } from "./powerTarget";
import { EVENT_MARGIN } from "./tabLook";
import { followPowerEvent, setPowerEvent } from "./tabsApi";

const MIN = 5;
const MAX = 90;
const STEP = 5;

/** When the low battery tab starts. */
export const LowBatteryCard: FC<{ target: PowerTarget }> = ({ target }) => {
  const { t } = useI18n();
  const { state, scope, game, event } = target;
  const appid = scope === "game" ? game?.appid ?? null : null;
  const ownLine = useRef<HTMLDivElement>(null);
  const [pending, setPending] = useState<number | null>(null);
  const writes = useDelayedWrites(game?.appid, appid ?? "");
  useEffect(() => setPending(null), [event?.threshold, appid]);
  if (!state || !event) return null;
  const threshold = pending ?? event.threshold;
  const own = appid !== null && state.event.game !== null;
  const save = (enabled: boolean, level: number) =>
    changePowerTabs(() => setPowerEvent(enabled, level, appid ? "game" : "global", appid));
  const step = (by: number, icon: ReactNode, label: string) => (
    <QamAction
      label={t(label)}
      onPress={() => {
        const level = Math.min(MAX, Math.max(MIN, threshold + by));
        if (level === threshold) return;
        setPending(level);
        writes.schedule("threshold", () => void save(true, level));
      }}
      style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", width: 36, height: 32, borderRadius: theme.shape.control, background: theme.color.hairline, color: theme.color.textPrimary, cursor: "pointer" }}
    >
      {icon}
    </QamAction>
  );
  return (
    <div style={{ ...theme.card, padding: theme.space.md, overflow: "hidden" }}>
      <ToggleField
        label={t("power.event.title", { n: threshold })}
        description={event.enabled ? t("power.event.ends", { n: threshold + EVENT_MARGIN }) : t("power.event.desc")}
        checked={event.enabled}
        onChange={(enabled) => {
          writes.drop("threshold");
          void save(enabled, threshold);
        }}
        bottomSeparator="none"
      />
      {event.enabled && (
        <Focusable flow-children="row" style={{ display: "flex", alignItems: "center", justifyContent: "flex-end", gap: theme.space.md }}>
          {step(-STEP, <LuMinus size={16} />, "power.event.lower")}
          <span aria-live="polite" style={{ minWidth: 48, textAlign: "center", fontSize: theme.font.value, fontWeight: 700, color: theme.color.textPrimary }}>{threshold} %</span>
          {step(STEP, <LuPlus size={16} />, "power.event.higher")}
        </Focusable>
      )}
      {own && (
        <div ref={ownLine} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: theme.space.xs, marginTop: theme.space.xs, fontSize: theme.font.caption, color: theme.color.textMuted }}>
          <span>{t("power.origin.game", { game: game?.name ?? "" })}</span>
          <QamAction onPress={() => { refocusWhenRemoved(ownLine.current); writes.cancel(); setPending(null); return changePowerTabs(() => followPowerEvent(appid)); }} part="power-origin" style={{ padding: `2px ${theme.space.sm}px`, borderRadius: theme.shape.control, boxShadow: `inset 0 0 0 1px ${theme.color.outline}`, color: theme.color.textPrimary }}>
            {t("power.origin.useAll")}
          </QamAction>
        </div>
      )}
    </div>
  );
};
