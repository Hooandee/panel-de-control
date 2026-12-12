import { addEventListener, callable, removeEventListener } from "@decky/api";
import { focusedAppValue } from "../../platform/gameFocus";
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
  let timer: number | undefined;
  const sync = (renew = false) => {
    const appid = runtime.shortcutAppid();
    const focused = appid !== null && focusedAppValue()?.Value === appid;
    arm(focused ? appid : null, renew);
  };
  const focus = focusedAppValue()?.Subscribe?.(() => sync());
  const update = () => {
    sync();
    if (runtime.shortcutAppid() === null) {
      window.clearInterval(timer);
      timer = undefined;
    } else if (timer === undefined) {
      timer = window.setInterval(() => sync(true), focus?.Unregister ? 4000 : 1000);
    }
  };
  const unsubscribe = runtime.subscribe(update);
  const event = addEventListener<[number]>("hud_v2_toggle", (appid) => {
    if (appid === armed && focusedAppValue()?.Value === appid) runtime.toggleShortcut(appid);
  });
  update();
  return () => {
    unsubscribe();
    focus?.Unregister?.();
    window.clearInterval(timer);
    removeEventListener("hud_v2_toggle", event);
    arm(null);
  };
}
