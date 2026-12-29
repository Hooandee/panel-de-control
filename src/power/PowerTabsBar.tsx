import { type CSSProperties, type FC, type RefObject, useLayoutEffect, useRef } from "react";
import { Focusable } from "@decky/ui";
import { LuArrowRightLeft, LuGamepad2, LuLayoutGrid } from "react-icons/lu";

import { MarqueeText } from "../components/MarqueeText";
import { QamAction } from "../components/QamAction";
import { backgroundBehind } from "../components/solidTitleBar";
import { useI18n } from "../i18n";
import { PDC_ROOT } from "../focus";
import { theme } from "../theme";
import { eventOf, powerText, tabColor, tabIcon, tabName } from "./tabLook";
import { pickPowerTab, type PowerTarget } from "./powerTarget";
import type { PowerTabId } from "./tabsApi";

/** Decky's title stays over the top of the menu; the tabs stay right under it. */
function titleHeight(root: HTMLElement, scroller: HTMLElement): number {
  const view = root.ownerDocument.defaultView;
  for (let node: HTMLElement | null = root; view && node && node !== scroller; node = node.parentElement) {
    for (let before = node.previousElementSibling; before; before = before.previousElementSibling) {
      for (const element of [before, before.firstElementChild]) {
        if (element && view.getComputedStyle(element).position === "sticky") return element.getBoundingClientRect().height;
      }
    }
  }
  return 0;
}

function useStickyUnderTitle(ref: RefObject<HTMLElement | null>): void {
  useLayoutEffect(() => {
    const bar = ref.current;
    const scroller = bar?.closest<HTMLElement>("[id^='quickaccess_content_']");
    const root = bar?.closest<HTMLElement>(`.${PDC_ROOT}`);
    if (!bar || !scroller || !root) return;
    const previous = scroller.style.scrollPaddingTop;
    const place = () => {
      const top = titleHeight(root, scroller);
      bar.style.top = `${top}px`;
      bar.style.backgroundColor = backgroundBehind(bar) ?? theme.color.surface;
      // Steam scrolls the focus into view without knowing what covers the top.
      scroller.style.scrollPaddingTop = `${top + bar.getBoundingClientRect().height + theme.space.sm}px`;
    };
    place();
    const view = bar.ownerDocument.defaultView;
    const resize = view?.ResizeObserver ? new view.ResizeObserver(place) : null;
    resize?.observe(bar);
    return () => {
      resize?.disconnect();
      scroller.style.scrollPaddingTop = previous;
    };
  }, [ref]);
}

// The title above fades out over the first pixels under it.
const TITLE_FADE_PX = 10;

/** Whom the settings are for: the running game or every game. Nothing is written by switching. */
export const PowerScopeStrip: FC<{ gameName: string; scope: "global" | "game"; onScope: PowerTarget["onScope"] }> = ({ gameName, scope, onScope }) => {
  const { t } = useI18n();
  const game = scope === "game";
  return (
    <QamAction
      part="profile-scope"
      label={t(game ? "power.scope.label.game" : "power.scope.label.all", { game: gameName })}
      onPress={() => onScope(game ? "global" : "game")}
      style={{
        ...theme.card, display: "flex", alignItems: "center", gap: theme.space.sm, minWidth: 0,
        padding: `${theme.space.xs}px ${theme.space.xs}px ${theme.space.xs}px ${theme.space.sm}px`, cursor: "pointer",
      }}
    >
      <span style={{ display: "inline-flex", flexShrink: 0, color: theme.color.textPrimary }}>
        {game ? <LuGamepad2 size={15} /> : <LuLayoutGrid size={15} />}
      </span>
      <div style={{ flex: 1, minWidth: 0, fontSize: theme.font.body, fontWeight: 700, color: theme.color.textPrimary }}>
        <MarqueeText key={scope} text={game ? gameName : t("power.scope.all")} />
      </div>
      <span style={{
        display: "inline-flex", alignItems: "center", gap: theme.space.xs, flexShrink: 0,
        padding: `3px ${theme.space.sm}px`, borderRadius: theme.shape.chip, background: theme.color.hairline,
        fontSize: theme.font.caption, color: theme.color.textPrimary,
      }}>
        {t(game ? "power.scope.only" : "power.scope.everyone")} <LuArrowRightLeft size={11} />
      </span>
    </QamAction>
  );
};

const tabStyle = (color: string, selected: boolean): CSSProperties => ({
  // As wide as its name, so the longest one still fits.
  flex: "1 1 auto", minWidth: 0, boxSizing: "border-box", cursor: "pointer",
  padding: "5px",
  borderStyle: "solid", borderWidth: `2px 2px ${selected ? 0 : 2}px`,
  borderColor: selected ? color : "transparent",
  // The line under the rest is the top of the frame, open under the selected one.
  ...(selected ? { marginBottom: -2, paddingBottom: 9 } : null),
  borderRadius: `${theme.shape.inset}px ${theme.shape.inset}px 0 0`,
  background: selected ? "inherit" : theme.color.hairline,
});

export const PowerTabsBar: FC<{ target: PowerTarget; showPower: boolean }> = ({ target, showPower }) => {
  const { t } = useI18n();
  const bar = useRef<HTMLDivElement>(null);
  useStickyUnderTitle(bar);
  const { state, game, scope, tab, tabs } = target;
  if (!state) return null;
  const own = scope === "game";
  const event = eventOf(state, own);
  const under = (id: PowerTabId) => {
    if (id === state.ruling) return t("power.inUse");
    if (id === "low_battery" && !event.enabled) return t("power.event.off");
    const values = state.tabs[id];
    return showPower && state.tdp_supported ? powerText(t, ((own && values.game) || values.everyone).tdp, state.unit) : " ";
  };
  return (
    <div ref={bar} data-pdc-part="power-tabs" style={{ position: "sticky", top: 0, zIndex: 3, display: "flex", flexDirection: "column", gap: 6, paddingTop: TITLE_FADE_PX, marginTop: -6 }}>
      {game && scope && <PowerScopeStrip gameName={game.name} scope={scope} onScope={target.onScope} />}
      {tabs.length > 0 && (
        <Focusable flow-children="row" role="tablist" style={{ display: "flex", gap: 5, background: "inherit", borderBottom: `2px solid ${tab ? tabColor(tab) : "transparent"}` }}>
          {tabs.map((id) => {
            const color = tabColor(id);
            const selected = id === tab;
            return (
              <Focusable
                key={id}
                role="tab"
                aria-selected={selected}
                data-power-tab={id}
                onActivate={() => pickPowerTab(id)}
                onClick={() => pickPowerTab(id)}
                style={tabStyle(color, selected)}
              >
                <div style={{ display: "flex", alignItems: "center", gap: theme.space.xs, minWidth: 0, fontSize: theme.font.body, fontWeight: 700, color: selected ? theme.color.textPrimary : theme.color.textMuted }}>
                  <span style={{ display: "inline-flex", flexShrink: 0, color }}>{tabIcon(id, 14)}</span>
                  <span style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{tabName(t, id, event.threshold)}</span>
                </div>
                <div style={{ fontSize: theme.font.caption, lineHeight: 1.3, fontWeight: id === state.ruling ? 700 : 400, color: id === state.ruling ? color : theme.color.textMuted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {under(id)}
                </div>
              </Focusable>
            );
          })}
        </Focusable>
      )}
    </div>
  );
};
