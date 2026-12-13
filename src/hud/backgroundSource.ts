import type { InstalledGame } from "../ambient/steam/librarySources";
import type { HudShot } from "./steam/screenshots";

export const THUMB_WIDTH = 320;
export const STAGE_WIDTH = 1280;

export interface HudBackgroundSource {
  catalog(): Promise<{ shots: HudShot[]; games: InstalledGame[] }>;
  image(kind: "shot" | "art", id: string, width: number): Promise<string | null>;
  gameName(appid: number): string;
}

export let hudBackgroundSource: HudBackgroundSource | undefined;
export function setHudBackgroundSource(source: HudBackgroundSource): void {
  hudBackgroundSource = source;
}
