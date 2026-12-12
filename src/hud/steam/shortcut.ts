import { addEventListener, callable, removeEventListener } from "@decky/api";
import { focusedValue } from "../../platform/gameFocus";
import { hudFailed } from "./hudLog";
import type { HudRuntime } from "./runtime";

const listen = callable<[number | null], void>("hud_v2_shortcut");

// Steam keeps the HUD drawn under its side menus. A shortcut needs actual game focus.
export function bindShortcut(runtime: HudRuntime): () => void {
  let armed: number | null | undefined;
  let queue = Promise.resolve();
  const arm = (appid: number | null, renew = false) => {
    if (appid === armed && !(appid && renew)) return;
    armed = appid;
    queue = queue.then(() => armed === appid ? listen(appid) : undefined).catch((error) => {
      if (armed === appid) armed = undefined;
      hudFailed("shortcut_failed", error);
    });
  };
  const target = () => {
    const { state, game, steamInFront } = runtime.snapshot();
    const settings = state?.settings;
    return settings?.enabled && settings.mode === "v2" && settings.shortcut && game && !steamInFront
      && focusedValue()?.Value === game.liveAppid ? game.liveAppid : null;
  };
  const update = () => arm(target());
  const unsubscribe = runtime.subscribe(update);
  const event = addEventListener<[number]>("hud_v2_toggle", (appid) => {
    if (appid === armed && appid === target()) runtime.toggleShortcut(appid);
  });
  const focus = focusedValue()?.Subscribe?.(update);
  // Renew a short backend lease even when the overlay is hidden and samples are stopped.
  const timer = window.setInterval(() => arm(target(), true), focus?.Unregister ? 4000 : 1000);
  update();
  return () => {
    unsubscribe();
    focus?.Unregister?.();
    window.clearInterval(timer);
    removeEventListener("hud_v2_toggle", event);
    arm(null);
  };
}
