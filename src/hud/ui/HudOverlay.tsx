import { findSP } from "@decky/ui";
import { FC, useEffect, useLayoutEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";

import { useI18n } from "../../i18n";
import { OverGameComposition, UIComposition, canDrawOverGames } from "../../platform/overGameComposition";
import { setTopCentreReach } from "../../platform/topCentre";
import { resolveLayout } from "../core/restyle";
import { groupsOf, metricsOf } from "../core/groups";
import { ensureFonts } from "./fonts";
import { GroupView } from "./pieces";
import { useHudRuntime, useHudView } from "./useHudRuntime";

const HOST_ID = "pdc-hud-v2";

function mainWindow(): Window | null {
  try {
    return findSP() ?? null;
  } catch {
    return null;
  }
}

/** Drawn in Steam's main window over the running game; only looked at, so nothing in it is focusable. */
export const HudOverlay: FC = () => {
  const runtime = useHudRuntime();
  const view = useHudView(runtime);
  const { lang } = useI18n();
  const [win] = useState(mainWindow);
  const [host, setHost] = useState<HTMLDivElement | null>(null);
  const settings = view.state?.settings;
  const visible = !!(runtime && settings?.enabled && settings.mode === "v2" && view.game && !view.steamInFront && canDrawOverGames());
  const layout = useMemo(() => (settings ? resolveLayout(settings) : null), [settings]);
  const capabilities = view.state?.capabilities;
  const groups = useMemo(() => (layout ? groupsOf(layout, capabilities) : []), [layout, capabilities]);
  const metrics = useMemo(() => (layout ? metricsOf(layout, capabilities) : []), [layout, capabilities]);
  const metricsKey = metrics.join(",");

  useEffect(() => runtime?.markOverlayMounted(), [runtime]);

  useEffect(() => {
    const doc = win?.document;
    if (!visible || !doc?.body) return;
    ensureFonts(doc);
    doc.getElementById(HOST_ID)?.remove();
    const node = doc.createElement("div");
    node.id = HOST_ID;
    // Themes that set one font on every element (Duo) leave this subtree alone: the design picks its own.
    node.setAttribute("data-pdc-own-font", "");
    Object.assign(node.style, { position: "fixed", inset: "0", pointerEvents: "none", zIndex: "2147482990", contain: "strict" });
    doc.body.appendChild(node);
    setHost(node);
    return () => {
      node.remove();
      setHost(null);
    };
  }, [visible, win]);

  const liveAppid = view.game?.liveAppid ?? null;
  useEffect(() => {
    if (!runtime || !visible) return;
    void runtime.stream.watch(true, metrics, liveAppid);
    // metricsKey stands for metrics: a new array with the same ids must not call the backend again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runtime, visible, metricsKey, liveAppid]);

  useEffect(() => {
    if (!runtime || !visible) return;
    return () => void runtime.stream.watch(false, []);
  }, [runtime, visible]);

  // A group across the top centre pushes Panel's in-game notices down under it.
  const topKeys = groups.filter((group) => group.anchor === "tc" && group.y < 0.2).map((group) => group.key).join(",");
  useLayoutEffect(() => {
    if (!host || !topKeys) { setTopCentreReach(0); return; }
    const measure = () => setTopCentreReach(Math.max(0, ...topKeys.split(",").map((key) => host.querySelector<HTMLElement>(`[data-group="${CSS.escape(key)}"]`)?.getBoundingClientRect().bottom ?? 0)));
    measure();
    const view = host.ownerDocument.defaultView;
    const timer = view?.setInterval(measure, 2000);
    return () => { if (timer) view?.clearInterval(timer); setTopCentreReach(0); };
    // A new look changes the group's height under the same keys.
  }, [host, topKeys, layout]);

  if (!visible || !host || !runtime) return null;
  return (
    <>
      <OverGameComposition level={UIComposition.Notification} />
      {createPortal(groups.map((group) => <GroupView key={group.key} group={group} source={runtime.stream} locale={lang} />), host)}
    </>
  );
};
