import { canDrawOverGames } from "../../platform/overGameComposition";
import type { HudView } from "../steam/runtime";

export const HUD_HOST_ID = "pdc-hud-v2";

export type ShownReason = "shown" | "loading" | "off" | "classic" | "no_game" | "steam_in_front" | "shortcut" | "cannot_draw";

export function whyShown(view: HudView, ready: boolean): ShownReason {
  const settings = view.state?.settings;
  if (!ready || !settings) return "loading";
  if (!settings.enabled) return "off";
  if (settings.mode !== "v2") return "classic";
  if (!view.game) return "no_game";
  if (view.steamInFront) return "steam_in_front";
  if (view.hiddenByShortcut) return "shortcut";
  if (!canDrawOverGames()) return "cannot_draw";
  return "shown";
}
