import { addEventListener, callable, removeEventListener } from "@decky/api";
import { focusedAppValue, subscribeAppFocus } from "../../platform/gameFocus";
import { hudFailed } from "./hudLog";
import type { HudRuntime } from "./runtime";

const listen = callable<[number | null], void>("hud_v2_shortcut");

// Steam keeps the HUD drawn under its side menus. A shortcut needs actual game focus.
export function bindShortcut(runtime: HudRuntime): () => void {
  let armed: number | null | undefined;
  const arm = (appid: number | null, renew = false) => {
    if (appid === armed && !(appid && renew)) return;
    armed = appid;
    void listen(appid).catch((error) => {
      if (armed === appid) armed = undefined;
      hudFailed("shortcut_failed", error);
    });
  };
  let stopWatching: (() => void) | undefined;
  const sync = (renew = false) => {
    const appid = runtime.shortcutAppid();
    arm(appid !== null && focusedAppValue()?.Value === appid ? appid : null, renew);
  };
  const update = () => {
    sync();
    if (runtime.shortcutAppid() === null) {
      stopWatching?.();
      stopWatching = undefined;
    } else if (!stopWatching) {
      const stopFocus = subscribeAppFocus(() => sync());
      const timer = window.setInterval(() => sync(true), 4000);
      stopWatching = () => {
        window.clearInterval(timer);
        stopFocus();
      };
    }
  };
  const unsubscribe = runtime.subscribe(update);
  const event = addEventListener<[number]>("hud_v2_toggle", (appid) => {
    if (appid === armed && focusedAppValue()?.Value === appid) runtime.toggleShortcut(appid);
  });
  update();
  return () => {
    unsubscribe();
    stopWatching?.();
    removeEventListener("hud_v2_toggle", event);
    arm(null);
  };
}
