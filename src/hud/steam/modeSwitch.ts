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
export async function hideSteamHudForV2(overlay: Pick<Overlay, "diagnostics" | "ensureHudHidden">): Promise<boolean> {
  const level = overlay.diagnostics().raw_level;
  if (level !== null && level !== 0) writeString(LEVEL_KEY, String(level));
  const outcome = (await overlay.ensureHudHidden())?.last_deactivation?.outcome;
  return outcome === "confirmed" || outcome === "already_hidden";
}

// Steam's store may not be hydrated yet at plugin load, and the hide then reports unavailable.
const HIDE_RETRY_MS = [1000, 2000, 5000, 10000, 20000, 30000];

export interface HideRetry {
  delays?: readonly number[];
  cancelled?: () => boolean;
  sleep?: (ms: number) => Promise<void>;
}

/**
 * Once the persisted mode is known, v2 takes Steam's overlay down without waiting for a game report,
 * retrying until the hide is confirmed. Nothing is decided (and v2 is never hidden) while the state is unknown.
 */
export async function hideSteamHudWhenV2Loaded(
  runtime: { whenLoaded(): Promise<void>; snapshot(): { state: { settings: HudSettings } | null } },
  overlay: Pick<Overlay, "diagnostics" | "ensureHudHidden">,
  { delays = HIDE_RETRY_MS, cancelled = () => false, sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms)) }: HideRetry = {},
): Promise<void> {
  await runtime.whenLoaded();
  for (let attempt = 0; ; attempt++) {
    if (cancelled()) return;
    const mode = runtime.snapshot().state?.settings.mode;
    if (mode === "classic") return;
    if (mode === "v2" && (await hideSteamHudForV2(overlay))) return;
    if (attempt >= delays.length) return;
    await sleep(delays[attempt]);
  }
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
