import type { SteamOverlayController } from "../../mangohud/steamOverlay";
import { readString, removeString, writeString } from "../../system/pdcStorage";
import type { HudSettings } from "../core/types";

// Steam's own raw performance-overlay level, kept while HUD v2 owns the screen so
// switching back restores exactly what the user had. Durable ("pdc:") so a plugin reload
// in between does not lose it.
const LEVEL_KEY = "pdc:hud.steamLevelBeforeV2";

type Overlay = Pick<SteamOverlayController, "diagnostics" | "ensureHudHidden" | "ensureFullHudVisible" | "rememberHiddenLevel">;

export interface ModeSwitchPorts {
  overlay: Overlay;
  settings: HudSettings;
  /** "Mostrar HUD" of the classic (MangoHud) HUD in the scope being edited. */
  classicEnabled: boolean;
  setClassicEnabled(enabled: boolean): void;
  save(settings: HudSettings): Promise<void>;
}

const storedLevel = (): number | null => {
  const level = Number(readString(LEVEL_KEY));
  return Number.isInteger(level) && level > 0 && level <= 4 ? level : null;
};

/** Hides Steam's own overlay for v2, remembering the user's level so switching back restores it. */
export async function hideSteamHudForV2(overlay: Pick<Overlay, "diagnostics" | "ensureHudHidden">): Promise<void> {
  const level = overlay.diagnostics().raw_level;
  if (level !== null && level !== 0) writeString(LEVEL_KEY, String(level));
  await overlay.ensureHudHidden();
}

/** Once the persisted mode is known, v2 takes Steam's overlay down without waiting for a game report. Nothing is decided while the state is unknown. */
export async function hideSteamHudWhenV2Loaded(
  runtime: { whenLoaded(): Promise<void>; snapshot(): { state: { settings: HudSettings } | null } },
  overlay: Pick<Overlay, "diagnostics" | "ensureHudHidden">,
): Promise<void> {
  await runtime.whenLoaded();
  if (runtime.snapshot().state?.settings.mode === "v2") await hideSteamHudForV2(overlay);
}

/**
 * One master state follows the switch: "Mostrar HUD" keeps its value, the other HUD stays hidden.
 * v1 is hidden through Steam's overlay level (with readback) before v2 is shown, so both never draw together.
 */
export async function switchHudMode(to: HudSettings["mode"], ports: ModeSwitchPorts): Promise<void> {
  const { overlay, settings } = ports;
  if (to === "v2") {
    await hideSteamHudForV2(overlay);
    await ports.save({ ...settings, mode: "v2", enabled: ports.classicEnabled });
    return;
  }
  const master = settings.enabled;
  if (master !== ports.classicEnabled) ports.setClassicEnabled(master);
  overlay.rememberHiddenLevel(storedLevel());
  // Steam's level is what brings MangoHud back, so it goes first; the save runs alongside it.
  const raising = master ? overlay.ensureFullHudVisible() : null;
  await ports.save({ ...settings, mode: "classic" });
  if (!raising) return;
  const after = await raising;
  const outcome = after.last_activation.outcome;
  if (outcome === "confirmed" || outcome === "already_visible") removeString(LEVEL_KEY);
}
