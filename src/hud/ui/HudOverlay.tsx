import { findSP } from "@decky/ui";
import { FC, useEffect, useLayoutEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";

import { useI18n } from "../../i18n";
import { OverGameComposition, UIComposition } from "../../platform/overGameComposition";
import { setTopCentreReach } from "../../platform/topCentre";
import { resolveLayout } from "../core/restyle";
import { groupsOf, isUnsupported, metricsOf } from "../core/groups";
import { ensureFonts } from "./fonts";
import { GroupView } from "./pieces";
import { hudEvent } from "../steam/hudLog";
import { HUD_HOST_ID, whyShown } from "./shown";
import { useHudRuntime, useHudView } from "./useHudRuntime";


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
  const shown = whyShown(view, !!runtime);
  const visible = shown === "shown";
  const layout = useMemo(() => (settings ? resolveLayout(settings) : null), [settings]);
  const capabilities = view.state?.capabilities;
  const metrics = useMemo(() => (layout ? metricsOf(layout, capabilities) : []), [layout, capabilities]);
  const missingTemperature = layout?.pieces.some((piece) =>
    !piece.hidden && piece.metric?.endsWith("_temp") && isUnsupported(piece, capabilities));
  useEffect(() => {
    if (!runtime || !visible || !missingTemperature) return;
    const timer = window.setInterval(() => void runtime.refreshCapabilities(), 60_000);
    return () => window.clearInterval(timer);
  }, [runtime, visible, missingTemperature]);

  const watchesEfficiency = visible && metrics.includes("fps_per_watt");
  const [hasEfficiency, setHasEfficiency] = useState(false);
  useLayoutEffect(() => {
    if (!runtime || !watchesEfficiency) { setHasEfficiency(false); return; }
    const stream = runtime.stream;
    setHasEfficiency(stream.latest()?.values.fps_per_watt != null);
    return stream.subscribe(snapshot => setHasEfficiency(snapshot.values.fps_per_watt != null));
  }, [runtime, watchesEfficiency]);
  const groups = useMemo(() => {
    if (!layout) return [];
    return groupsOf(layout, capabilities, watchesEfficiency && !hasEfficiency ? "fps_per_watt" : undefined);
  }, [layout, capabilities, watchesEfficiency, hasEfficiency]);
  const metricsKey = metrics.join(",");

  useEffect(() => runtime?.markOverlayMounted(), [runtime]);
  // Why the HUD is or is not on screen, each time that changes. One event name per reason: events of one name are
  // coalesced over a second, which would hide a flicker.
  useEffect(() => { if (runtime) hudEvent(`shown_${shown}`, { appid: view.game?.liveAppid ?? null }); }, [runtime, shown, view.game?.liveAppid]);

  useEffect(() => {
    const doc = win?.document;
    if (!visible || !doc?.body) return;
    ensureFonts(doc);
    doc.getElementById(HUD_HOST_ID)?.remove();
    const node = doc.createElement("div");
    node.id = HUD_HOST_ID;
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
