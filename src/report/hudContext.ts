import type { HudView } from "../hud/steam/runtime";
import type { HudStream } from "../hud/steam/stream";
import { whyShown } from "../hud/ui/shown";

export interface HudReportSource {
  view: HudView | null;
  stream: Pick<HudStream, "lastReceivedAt"> | null;
  /** The overlay's host in Steam's main window, as drawn now. */
  host: Element | null;
  now: number;
}

/** HUD v2 as the report sees it: settings by id, why it is or is not on screen, and what it is drawing. No design names. */
export function hudV2ReportContext({ view, stream, host, now }: HudReportSource): Record<string, unknown> {
  if (!view) return { runtime: false };
  const settings = view.state?.settings;
  const received = stream?.lastReceivedAt() ?? null;
  const layout = settings?.layouts?.[settings.active];
  return {
    runtime: true,
    shown: whyShown(view, true),
    load_failed: view.loadFailed,
    overlay_mounted: view.overlayMounted,
    steam_in_front: view.steamInFront,
    game: view.game ? { live_appid: view.game.liveAppid ?? null } : null,
    settings: settings ? {
      mode: settings.mode, enabled: settings.enabled, active: settings.active, skin: settings.skin ?? null, rate_hz: settings.rateHz,
      own_designs: Object.keys(settings.layouts ?? {}).length, own_pieces: layout?.pieces.length ?? null,
    } : null,
    fps_source: view.state?.fpsSource ?? null,
    missing_sensors: Object.entries(view.state?.capabilities ?? {}).filter(([, found]) => found === false).map(([metric]) => metric).sort(),
    host: host ? { groups: host.querySelectorAll("[data-group]").length } : null,
    last_snapshot_age_s: received === null ? null : Math.round((now - received) / 1000),
  };
}
