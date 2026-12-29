import { type FC, useEffect, useState } from "react";
import { PanelSectionRow } from "@decky/ui";
import { LuTimer } from "react-icons/lu";

import { ContainedSlider } from "../components/ContainedSlider";
import { QamAction } from "../components/QamAction";
import { useI18n } from "../i18n";
import { theme } from "../theme";
import { useDelayedWrites } from "./delayedWrites";
import { offeredLimit, useFpsLimiter } from "./fpsLimit";
import { PowerOrigin } from "./PowerOrigin";
import { changePowerTabs, holdPowerTab, usePowerTarget } from "./powerTarget";
import { usePowerPresence } from "./presence";
import { returnFpsToSteam, setFpsLimit } from "./tabsApi";

export const FpsLimitCard: FC = () => {
  const { t } = useI18n();
  const { limiter, ownProfile } = useFpsLimiter();
  const { state, tab, scope, game, values } = usePowerTarget();
  const appid = scope === "game" ? game?.appid ?? null : null;
  const [dragged, setDragged] = useState<number | null>(null);
  const writes = useDelayedWrites(game?.appid, `${tab}:${appid}`);
  const present = !!limiter && !!state && !!tab && !!values;
  usePowerPresence("fps", present);
  const saved = values?.fps.limit ?? null;
  useEffect(() => setDragged(null), [tab, appid, saved]);
  if (!present) return null;

  // No limit goes last: further right is always more frames.
  const steps = [...limiter.options, 0];
  const chosen = dragged ?? saved;
  const shown = chosen === null ? limiter.value : offeredLimit(chosen, limiter.options);
  const position = Math.max(0, steps.indexOf(shown));
  const label = shown === 0 ? t("power.fps.free") : `${shown} FPS`;
  return (
    <PanelSectionRow>
      <div style={{ ...theme.card, padding: theme.space.md, overflow: "hidden" }}>
        <div style={{ display: "flex", alignItems: "center", gap: theme.space.sm, fontSize: theme.font.body, color: theme.color.textPrimary }}>
          <LuTimer size={16} color={theme.color.accent} />
          <span style={{ flex: 1, minWidth: 0, fontWeight: 700 }}>{t("power.fps.title")}</span>
          <span style={{ fontWeight: 700 }}>{label}</span>
        </div>
        <ContainedSlider
          value={position} min={0} max={steps.length - 1} step={1} showValue={false}
          onChange={(index) => {
            const fps = steps[index];
            if (fps === undefined) return;
            holdPowerTab();
            setDragged(fps);
            writes.schedule("fps", () => void changePowerTabs(() => setFpsLimit(tab, fps, appid ? "game" : "global", appid)));
          }}
        />
        {(chosen === null || ownProfile) && (
          <div style={{ fontSize: theme.font.caption, lineHeight: 1.35, color: ownProfile ? theme.color.warn : theme.color.textMuted }}>
            {t(ownProfile ? "power.fps.ownProfile" : "power.fps.steam")}
          </div>
        )}
        <PowerOrigin kind="fps" />
        {state.fps.chosen && (
          <QamAction
            onPress={() => changePowerTabs(returnFpsToSteam)}
            style={{ marginTop: theme.space.sm, padding: `6px ${theme.space.md}px`, borderRadius: theme.shape.control, boxShadow: `inset 0 0 0 1px ${theme.color.outline}`, textAlign: "center", fontSize: theme.font.caption, color: theme.color.textPrimary }}
          >
            {t("power.fps.return")}
          </QamAction>
        )}
      </div>
    </PanelSectionRow>
  );
};
