import { type FC, useEffect, useRef, useState } from "react";
import { PanelSectionRow } from "@decky/ui";
import { LuTimer } from "react-icons/lu";

import { ContainedSlider } from "../components/ContainedSlider";
import { QamAction } from "../components/QamAction";
import { useI18n } from "../i18n";
import { refocusWhenRemoved } from "../navigation/refocusWhenRemoved";
import { theme } from "../theme";
import { useDelayedWrites } from "./delayedWrites";
import { chooseFps, offeredLimit, useFpsLimiter } from "./fpsLimit";
import { PowerOrigin } from "./PowerOrigin";
import { changePowerTabs, holdPowerTab, usePowerTarget } from "./powerTarget";
import { usePowerPresence } from "./presence";
import { returnFpsToSteam } from "./tabsApi";

const SETTLE_MS = 5000;

export const FpsLimitCard: FC = () => {
  const { t } = useI18n();
  const { limiter, ownProfile } = useFpsLimiter();
  const { state, tab, scope, game, values, inUse } = usePowerTarget();
  const giveBack = useRef<HTMLDivElement>(null);
  const appid = scope === "game" ? game?.appid ?? null : null;
  const [dragged, setDragged] = useState<number | null>(null);
  const writes = useDelayedWrites(game?.appid, `${tab}:${appid}`, "fps");
  const present = !!limiter && !!state && !!tab && !!values;
  usePowerPresence("fps", present);
  const saved = values?.fps.limit ?? null;
  useEffect(() => setDragged(null), [tab, appid, saved]);
  // Steam takes a moment to follow; past it, what it has instead was chosen there.
  const applied = state?.fps.limit ?? null;
  const differs = inUse && !ownProfile && !!limiter && dragged === null && applied !== null
    && limiter.value !== offeredLimit(applied, limiter.options);
  const [moved, setMoved] = useState(false);
  useEffect(() => {
    setMoved(false);
    if (!differs) return undefined;
    const timer = setTimeout(() => setMoved(true), SETTLE_MS);
    return () => clearTimeout(timer);
  }, [differs, applied, tab, appid]);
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
            writes.schedule("fps", () => void changePowerTabs(() => chooseFps(tab, fps, appid)));
          }}
        />
        {(chosen === null || ownProfile || moved) && (
          <div style={{ fontSize: theme.font.caption, lineHeight: 1.35, color: ownProfile || moved ? theme.color.warn : theme.color.textMuted }}>
            {ownProfile ? t("power.fps.ownProfile") : moved
              ? t("power.fps.moved", { fps: limiter.value === 0 ? t("power.fps.free") : `${limiter.value} FPS` }) : t("power.fps.steam")}
          </div>
        )}
        <PowerOrigin kind="fps" />
        {state.fps.chosen && appid === null && (
          <div ref={giveBack}><QamAction
            onPress={() => { refocusWhenRemoved(giveBack.current); writes.cancel(); setDragged(null); return changePowerTabs(returnFpsToSteam); }}
            style={{ marginTop: theme.space.sm, padding: `6px ${theme.space.md}px`, borderRadius: theme.shape.control, boxShadow: `inset 0 0 0 1px ${theme.color.outline}`, textAlign: "center", fontSize: theme.font.caption, color: theme.color.textPrimary }}
          >
            {t("power.fps.return")}
          </QamAction></div>
        )}
      </div>
    </PanelSectionRow>
  );
};
