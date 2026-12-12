import { registerCatalog } from "../i18n";
import { createSteamFocusPort } from "../platform/gameFocus";
import type { GameSessionPort } from "../platform/gameSessions";
import { registerGlobal } from "../platform/globalComponent";
import { steamOverlay } from "../mangohud/steamOverlay";
import { hideSteamHudWhenV2Loaded } from "./steam/modeSwitch";
import { bindShortcut } from "./steam/shortcut";
import { hudRpc, hudStreamPort } from "./steam/rpc";
import { steamPlaytime } from "./steam/playtime";
import { HudRuntime } from "./steam/runtime";
import { HudStream } from "./steam/stream";
import { HudOverlay } from "./ui/HudOverlay";
import { closeHudEditor } from "./ui/editor/openHudEditor";
import { HUD_EDITOR_STRINGS } from "./ui/editor/strings";
import { HUD_V2_STRINGS } from "./ui/strings";
import { setHudRuntime } from "./ui/useHudRuntime";
import { hudFailed } from "./steam/hudLog";

registerCatalog(HUD_V2_STRINGS);
registerCatalog(HUD_EDITOR_STRINGS);

export interface HudHost {
  gameSessions: GameSessionPort;
}

/** Starts the custom overlay at plugin load; the returned function tears it down completely. */
export function startHud(host: HudHost): () => Promise<void> {
  const runtime = new HudRuntime({ gameSessions: host.gameSessions, focus: createSteamFocusPort(), stream: new HudStream(hudStreamPort, steamPlaytime), rpc: hudRpc });
  setHudRuntime(runtime);
  runtime.start();
  const unbind = bindShortcut(runtime);
  let unloaded = false;
  void hideSteamHudWhenV2Loaded(runtime, steamOverlay, { cancelled: () => unloaded }).catch((error) => hudFailed("steam_hide_failed", error));
  const overlay = registerGlobal("PanelDeControlHudOverlay", HudOverlay);
  return () => {
    unloaded = true;
    unbind();
    closeHudEditor();
    overlay();
    setHudRuntime(null);
    return runtime.stop();
  };
}
