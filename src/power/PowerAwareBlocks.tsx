import { type CSSProperties, type FC, type ReactNode, useCallback, useMemo, useRef, useState } from "react";

import { ProfileStrip } from "../components/ProfileSelector";
import { Block, BLOCK_GAP } from "../customize/blocks";
import { useI18n } from "../i18n";
import { ensureDocumentStyle } from "../system/documentStyle";
import { theme } from "../theme";
import { LowBatteryCard } from "./LowBatteryCard";
import { PowerPresence, type PowerPresent, ShownBlocks } from "./presence";
import { PowerSideCard } from "./PowerSideCard";
import { PowerTabsBar } from "./PowerTabsBar";
import { type PowerTarget, usePowerTarget } from "./powerTarget";
import { EVENT_MARGIN, eventOf, rgbOf, tabColor, tabName } from "./tabLook";

/** Blocks whose values change with the charger and the battery. */
const POWER_AWARE = new Set(["tdp", "tdpWatts", "autoTdp", "fpsLimit", "cpu", "gpu", "curve"]);

const FRAME_STYLE_ID = "pdc-power-frame";
// Steam's sliders are at least 270 px wide, more than what is left inside the frame.
const FRAME_CSS = "[data-power-frame] div:has(> div > .SliderControlPanelGroup) { min-width: 0 !important; }";

// A function: blocks.tsx, which owns the gap, loads this module first.
const column = (): CSSProperties => ({ display: "flex", flexDirection: "column", gap: BLOCK_GAP });

function runsOf(ids: string[]): Array<{ aware: boolean; ids: string[] }> {
  const runs: Array<{ aware: boolean; ids: string[] }> = [];
  for (const id of ids) {
    const aware = POWER_AWARE.has(id);
    const last = runs[runs.length - 1];
    if (last?.aware === aware) last.ids.push(id);
    else runs.push({ aware, ids: [id] });
  }
  return runs;
}

const Blocks: FC<{ ids: string[] }> = ({ ids }) => <>{ids.map((id) => <Block key={id} id={id} />)}</>;

/** Says when what is on screen applies. */
const TabStatus: FC<{ target: PowerTarget }> = ({ target }) => {
  const { t } = useI18n();
  const { state, tab, inUse, scope } = target;
  if (!state || !tab) return null;
  const { threshold, enabled } = eventOf(state, scope === "game");
  const now = t("power.now", { tab: tabName(t, state.ruling, eventOf(state, true).threshold) });
  const when = tab === "charger" ? t("power.when.charger")
    : tab === "low_battery" ? t("power.when.low", { n: threshold })
      : state.ruling === "low_battery" ? t("power.when.above", { n: threshold + EVENT_MARGIN }) : t("power.when.battery");
  return (
    <div role="status" style={{ padding: `6px ${theme.space.sm}px`, background: `rgba(${rgbOf(tabColor(tab))}, 0.14)`, fontSize: theme.font.caption, lineHeight: 1.35, color: theme.color.textPrimary }}>
      {inUse ? <><b>{t("power.inUse.now")}</b> {t("power.inUse.hint")}</>
        : tab === "low_battery" && !enabled ? t("power.when.off") : `${when} ${now}`}
    </div>
  );
};

/** Keeps the same tree framed or not, so the blocks inside are never mounted again. */
const Frame: FC<{ target: PowerTarget; first: boolean; framed: boolean; children: ReactNode }> = ({ target, first, framed, children }) => {
  const { tab } = target;
  const color = framed && tab ? tabColor(tab) : null;
  const radius = theme.shape.container;
  const styled = useCallback((frame: HTMLElement | null) => {
    if (frame) ensureDocumentStyle(frame.ownerDocument, FRAME_STYLE_ID, FRAME_CSS);
  }, []);
  return (
    <div
      ref={styled}
      data-power-frame={color ? tab : undefined}
      style={color ? {
        boxSizing: "border-box", borderStyle: "solid", borderColor: color, borderWidth: first ? "0 2px 2px" : 2, overflow: "clip",
        ...(first ? { marginTop: -BLOCK_GAP, borderRadius: `0 0 ${radius}px ${radius}px` } : { borderRadius: radius }),
        // The ring on a focused control takes the tab's colour too.
        ["--pdc-accent-rgb" as string]: rgbOf(color),
      } : undefined}
    >
      {color && first ? <TabStatus target={target} /> : null}
      <div style={{ ...column(), ...(color ? { padding: 6 } : null) }}>
        {color && first && tab === "low_battery" ? <LowBatteryCard target={target} /> : null}
        {children}
      </div>
    </div>
  );
};

const FramedRuns: FC<{ ids: string[] }> = ({ ids }) => {
  const { t } = useI18n();
  const target = usePowerTarget();
  const { state, tab, tabs, game, scope, event } = target;
  const [present, setPresent] = useState<PowerPresent>({});
  const shown = !!state && Object.values(present).some(Boolean);
  // With low battery turned off there is nothing to set, so its blocks go; what they said about themselves still holds.
  const off = shown && tabs.length > 0 && tab === "low_battery" && !event?.enabled;
  const offNow = useRef(off);
  offNow.current = off;
  const report = useCallback((kind: keyof PowerPresent, there: boolean) => {
    if (!there && offNow.current) return;
    setPresent((current) => (!!current[kind] === there ? current : { ...current, [kind]: there }));
  }, []);
  const runs = useMemo(() => runsOf(ids), [ids]);
  const firstAware = runs.findIndex((run) => run.aware);
  const framed = shown && tabs.length > 0;
  const strip = game && scope && (shown || ids.includes("steamPerformance"));
  return (
    <PowerPresence.Provider value={report}>
      <div style={column()}>
        {strip && !shown ? <ProfileStrip gameName={game.name} scope={scope} onScope={target.onScope} /> : null}
        {runs.map((run, index) => run.aware ? (
          // No box of its own, so the bar stays on top for as long as the list goes on.
          <div key={index} style={{ display: "contents" }}>
            {index === firstAware && shown && (strip || framed) ? <PowerTabsBar target={target} showPower={!!(present.tdp || present.auto)} /> : null}
            <Frame target={target} first={index === firstAware} framed={framed}>
              {off ? null : <Blocks ids={run.ids} />}
            </Frame>
          </div>
        ) : (
          <div key={index} style={column()}>
            {framed && index === firstAware + 1 ? (
              <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{t("power.everyTab")}</div>
            ) : null}
            <Blocks ids={run.ids} />
          </div>
        ))}
      </div>
      {framed ? <PowerSideCard target={target} present={present} /> : null}
    </PowerPresence.Provider>
  );
};

/** A list of blocks where the ones that change with the charger sit inside the tab they belong to. */
export const PowerAwareBlocks: FC<{ ids: string[] }> = ({ ids }) =>
  ids.some((id) => POWER_AWARE.has(id) || id === "steamPerformance") ? (
    <ShownBlocks.Provider value={ids}><FramedRuns ids={ids} /></ShownBlocks.Provider>
  ) : <div style={column()}><Blocks ids={ids} /></div>;
