import type { GameAudioSource, JingleEnd } from "./types";

export const GAME_AUDIO_SOURCES: readonly GameAudioSource[] = ["auto", "trailerFirst", "musicOnly", "trailerOnly"];

export type GameAudioPick = "theme" | "trailer" | null;

/** The music branch can be a jingle or the soundtrack preview. */
export function pickGameAudio(source: GameAudioSource, available: { theme: boolean; trailer: boolean }): GameAudioPick {
  const theme = available.theme ? "theme" : null;
  const trailer = available.trailer ? "trailer" : null;
  switch (source) {
    case "trailerFirst": return trailer ?? theme;
    case "musicOnly": return theme;
    case "trailerOnly": return trailer;
    default: return theme ?? trailer;
  }
}

export type GamePhase = "initial" | "fallback" | "trailer" | "finished";

export function afterJingle(failed: boolean, end?: JingleEnd): GamePhase {
  return !failed && end === "music" ? "finished" : "fallback";
}
