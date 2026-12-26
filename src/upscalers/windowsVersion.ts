import { getUpscalersGame, getUpscalersOverview } from "../api";
import { readAppDetails, setWindowsVersion, usesProton } from "../launch/steamApi";
import { recordUiEvent } from "../system/uiEvents";
import { defaultChoice } from "./model";
import { cancelPendingInstall, queueForWindowsVersion } from "./pendingInstall";
import { initialBuild, testedDefault } from "./testedDefaults";
import type { JobGame } from "./jobRunner";
import type { UpscalerChoice } from "./types";

/** Moves a Linux game to its Windows build and leaves the upscaler queued for when Steam has it. */
export async function moveToWindows(game: JobGame, choice: UpscalerChoice): Promise<boolean> {
  const ok = await setWindowsVersion(game.liveAppid, true).catch(() => false);
  recordUiEvent("upscalers", "windows_version", { appid: game.liveAppid, stage: "switch" }, ok);
  if (ok) queueForWindowsVersion(game, choice);
  return ok;
}

export async function backToLinux(game: JobGame): Promise<boolean> {
  cancelPendingInstall(game.appid);
  const ok = await setWindowsVersion(game.liveAppid, false).catch(() => false);
  recordUiEvent("upscalers", "windows_version", { appid: game.liveAppid, stage: "back" }, ok);
  return ok;
}

/** Null while Steam still has work to do; "left" when the game went back to its Linux build. The upscaler is chosen
 *  here because a Linux build says nothing about what the Windows one supports. */
export async function windowsChoice(game: JobGame): Promise<UpscalerChoice | "left" | null> {
  const details = await readAppDetails(game.liveAppid);
  if (!details) return null;
  if (details.compatName && !usesProton(details)) return "left";
  const detail = await getUpscalersGame(game.appid);
  if (detail.native || detail.updating || !detail.analysis.target) return null;
  const overview = await getUpscalersOverview();
  const { build, model } = initialBuild(detail.preferred ?? overview.preferred, testedDefault(detail, game.appid, overview, null, false), false);
  recordUiEvent("upscalers", "windows_version", { appid: game.liveAppid, stage: "ready", build });
  return { ...defaultChoice(build), model };
}
