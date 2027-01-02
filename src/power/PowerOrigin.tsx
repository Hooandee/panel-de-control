import { type FC, useRef } from "react";

import type { GamePowerOwnerState } from "../api";
import { QamAction } from "../components/QamAction";
import { useI18n } from "../i18n";
import { refocusWhenRemoved } from "../navigation/refocusWhenRemoved";
import { theme } from "../theme";
import { resetPowerBlock } from "./delayedWrites";
import { changePowerTabs, usePowerTarget } from "./powerTarget";
import { eventOf, tabColor, tabIcon, tabName } from "./tabLook";
import { followPowerTab, type PowerKind } from "./tabsApi";

/** Whose values a block shows, which may be Steam's for the game, and the way back to everyone's. */
export const PowerOrigin: FC<{ kind: PowerKind; owner?: GamePowerOwnerState | null }> = ({ kind, owner }) => {
  const { t } = useI18n();
  const button = useRef<HTMLDivElement>(null);
  const { state, tab, tabs, scope, game, values } = usePowerTarget();
  if (!state || !tab || !values) return null;
  const { game: own, inherited, paused } = values[kind];
  const name = game?.name ?? "";
  const low = tab === "low_battery" && tabs.length > 0;
  const generalInherited = low && state.tabs[tab].everyone[kind].inherited;
  const follow = (keep: boolean) => () => {
    refocusWhenRemoved(button.current);
    resetPowerBlock(kind, scope ?? "global");
    return changePowerTabs(() => followPowerTab(tab, kind, scope ?? "global", game?.appid ?? null, keep));
  };
  let text = "";
  let action: { label: string; press: () => Promise<void> } | null = null;
  if (scope === "game") {
    if (own && !inherited) {
      text = t("power.origin.game", { game: name });
      action = { label: t(generalInherited ? "power.origin.likeBattery" : "power.origin.useAll"), press: follow(false) };
    } else {
      if (owner?.supported === true && owner.owner === "steam") text = t("steam.performance.profile.game");
      else if (inherited) text = t("power.origin.battery");
      if (paused) action = { label: t("power.origin.recover", { game: name }), press: follow(true) };
    }
  } else {
    if (inherited) text = t("power.origin.battery");
    else if (low) action = { label: t("power.origin.likeBattery"), press: follow(false) };
    const running = state.tabs[tab].game?.[kind];
    if (game && running?.game && !running.inherited) text = [text, t("power.origin.hasOwn", { game: name })].filter(Boolean).join(". ");
  }
  if (!text && !action) return null;
  return (
    <div data-power-origin={kind} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: theme.space.xs, marginTop: theme.space.sm, fontSize: theme.font.caption, lineHeight: 1.35, color: theme.color.textMuted }}>
      {text && <span>{text}</span>}
      {action && (
        <div ref={button}>
          <QamAction onPress={action.press} part="power-origin" style={{ padding: `2px ${theme.space.sm}px`, borderRadius: theme.shape.control, boxShadow: `inset 0 0 0 1px ${theme.color.outline}`, color: theme.color.textPrimary, cursor: "pointer" }}>
            {action.label}
          </QamAction>
        </div>
      )}
    </div>
  );
};

/** Which tab and which games an editor outside the tabs is changing. */
export const PowerContextLine: FC = () => {
  const { t } = useI18n();
  const { state, tab, tabs, scope, game } = usePowerTarget();
  if (!state || !tab || (!tabs.length && !game)) return null;
  const parts = [
    tabs.length ? tabName(t, tab, eventOf(state, scope === "game").threshold) : null,
    scope === "game" && game ? t("power.origin.game", { game: game.name }) : t("power.scope.all"),
  ].filter(Boolean);
  return (
    <div style={{ display: "flex", alignItems: "center", gap: theme.space.xs, fontSize: theme.font.caption, color: theme.color.textMuted }}>
      {tabs.length > 0 && <span style={{ display: "inline-flex", color: tabColor(tab) }}>{tabIcon(tab, 14)}</span>}
      {parts.join(". ")}
    </div>
  );
};
