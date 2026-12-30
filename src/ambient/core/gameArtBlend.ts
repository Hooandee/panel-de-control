import type { AmbientSettings, GameArtMode } from "./types";

export type NativeArt = "show" | "blend" | "hide";

export interface BackgroundChoice {
  mediaRef: string | null;
  nativeArt: NativeArt;
}

export const BLEND_GAME_ART_OPACITY = 0.45;

/**
 * On Home, blending with the library's rotation would leave a random game's picture behind while the player
 * moves through others, so the selected game's own art is shown. A picture fixed by hand stays.
 */
export function homeArtMode(background: Pick<AmbientSettings["background"], "gameArt" | "pinned" | "selectedRefs">, rotationRef: string | null): GameArtMode {
  const { gameArt, pinned, selectedRefs } = background;
  if (gameArt !== "blend" || !rotationRef?.startsWith("steam:")) return gameArt;
  return rotationRef === pinned || selectedRefs?.includes(rotationRef) ? "blend" : "game";
}

/** Per-game background wins, then the selected mode decides how Steam's game art shows over it. */
export function chooseBackground(
  mode: GameArtMode,
  rotationRef: string | null,
  selectedAppId: string | null,
  perGame: Record<string, string>,
): BackgroundChoice {
  const perGameRef = selectedAppId ? perGame[selectedAppId] : undefined;
  if (perGameRef) return { mediaRef: perGameRef, nativeArt: "hide" };
  if (mode === "game" || rotationRef === null) return { mediaRef: null, nativeArt: "show" };
  // Library art is already a game's picture: blending it with the selected game's art shows two games at once.
  const blend = mode === "blend" && !rotationRef.startsWith("steam:");
  return { mediaRef: rotationRef, nativeArt: blend ? "blend" : "hide" };
}
