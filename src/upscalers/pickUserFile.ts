import { openFilePicker } from "@decky/api";
import { holdPage } from "./pageMemory";
import type { GameDetail } from "./types";

// Steam remounts GameView before the selected file finishes installing.
export const pendingGamePicks = new Map<string, Promise<GameDetail | null>>();

const archives = ["zip", "7z", "rar"];

export async function pickUserFile(folder?: string | null, allowDll = false) {
  holdPage();
  const extensions = allowDll ? [...archives, "dll"] : archives;
  const picked = await openFilePicker(0 as never, folder ?? "/home", true, true, undefined, extensions).catch(() => null);
  return picked?.realpath;
}
