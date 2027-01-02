import type { CSSProperties, FC } from "react";
import { createPortal } from "react-dom";

import { useI18n } from "../i18n";
import { useQamSideHost } from "../platform/useQamSideHost";
import { theme } from "../theme";
import type { PowerTarget } from "./powerTarget";
import type { PowerPresent } from "./presence";
import { eventOf, fpsText, powerText, rgbOf, tabColor, tabName } from "./tabLook";
import type { PowerKind, PowerTabId, PowerTabValues } from "./tabsApi";

const WIDTH_PX = 310;

const dot = <span aria-hidden="true" style={{ display: "inline-block", width: 6, height: 6, marginLeft: 4, borderRadius: "50%", background: theme.color.textPrimary, verticalAlign: "middle" }} />;

/** Everything each tab uses for what is being played, beside the menu. Only to look at. */
export const PowerSideCard: FC<{ target: PowerTarget; present: PowerPresent }> = ({ target, present }) => {
  const { t } = useI18n();
  const { host, right } = useQamSideHost("pdc-power-side-card", WIDTH_PX);
  const { state, game, tabs } = target;
  if (!host || right === null || !state || !tabs.length) return null;
  const playing = game?.appid === state.appid ? game : null;
  const event = eventOf(state, !!playing);
  const columns = tabs.filter((tab) => tab !== "low_battery" || event.enabled);
  const valuesOf = (tab: PowerTabId): PowerTabValues => (playing && state.tabs[tab].game) || state.tabs[tab].everyone;
  const rows: Array<{ kind: PowerKind; label: string; text: (values: PowerTabValues) => string }> = [
    ...(state.tdp_supported ? [{ kind: "tdp" as const, label: t("nav.power"), text: (values: PowerTabValues) => powerText(t, values.tdp, state.unit) }] : []),
    ...(state.fps.chosen ? [{ kind: "fps" as const, label: "FPS", text: (values: PowerTabValues) => fpsText(t, values.fps.limit) }] : []),
    ...(present.fan || state.tdp_supported ? [{ kind: "fan" as const, label: t("power.side.fan"), text: (values: PowerTabValues) => t(`fans.preset.${values.fan.preset}`) }] : []),
  ];
  if (!rows.length) return null;
  const anyOwn = !!playing && columns.some((tab) => rows.some(({ kind }) => valuesOf(tab)[kind].game));
  const cell = (tab: PowerTabId, first: boolean, last: boolean): CSSProperties => {
    const color = tabColor(tab);
    const used = tab === state.ruling;
    const edge = `2px solid ${used ? color : "transparent"}`;
    return {
      minWidth: 0, padding: "5px 2px", textAlign: "center", fontWeight: 700, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis",
      borderLeft: edge, borderRight: edge, ...(first ? { borderTop: edge } : null), ...(last ? { borderBottom: edge } : null),
      borderRadius: `${first ? "8px 8px" : "0 0"} ${last ? "8px 8px" : "0 0"}`,
      background: used ? `rgba(${rgbOf(color)}, 0.16)` : undefined,
    };
  };
  const [before, after = ""] = t("power.side.now", { tab: "\u0000" }).split("\u0000");
  return createPortal(
    <div
      inert
      data-pdc-part="power-side-card"
      style={{
        position: "fixed", zIndex: 2147483000, top: 14, right, width: WIDTH_PX, boxSizing: "border-box", pointerEvents: "none",
        padding: 12, borderRadius: theme.shape.container, background: "rgba(8, 9, 13, 0.94)", color: theme.color.textPrimary,
        boxShadow: `inset 0 0 0 1px ${theme.color.hairline}, 0 10px 30px rgba(0, 0, 0, 0.5)`, fontSize: 13, lineHeight: 1.35,
      }}
    >
      <div style={{ fontSize: 14, fontWeight: 700, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{playing?.name ?? t("power.scope.all")}</div>
      <div style={{ marginBottom: 8, color: theme.color.textMuted }}>
        {before}<b style={{ color: tabColor(state.ruling) }}>{tabName(t, state.ruling, event.threshold)}</b>{after}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: `fit-content(96px) repeat(${columns.length}, minmax(0, 1fr))`, alignItems: "stretch" }}>
        <span />
        {columns.map((tab) => <span key={tab} style={{ ...cell(tab, true, false), color: tabColor(tab) }}>{tabName(t, tab, event.threshold)}</span>)}
        {rows.map(({ kind, label, text }, index) => [
          <span key={kind} style={{ padding: "5px 0", color: theme.color.textMuted, overflow: "hidden", textOverflow: "ellipsis" }}>{label}</span>,
          ...columns.map((tab) => (
            <span key={`${kind}:${tab}`} style={{ ...cell(tab, false, index === rows.length - 1), fontSize: kind === "fan" ? 11 : 13 }}>
              {text(valuesOf(tab))}{playing && valuesOf(tab)[kind].game && dot}
            </span>
          )),
        ])}
      </div>
      {anyOwn && <div style={{ marginTop: 6, color: theme.color.textMuted }}>{dot} {t("power.origin.game", { game: playing!.name })}</div>}
    </div>,
    host,
  );
};
