import { getUpscalersGame, getUpscalersOverview } from "../api";
import { movedToWindows, readAppDetails, setWindowsVersion, usesProton } from "../launch/steamApi";
import { recordUiEvent } from "../system/uiEvents";
import { defaultChoice } from "./model";
import { cancelPendingInstall, queueForWindowsVersion, type WindowsState } from "./pendingInstall";
import { initialBuild, testedDefault } from "./testedDefaults";
import type { JobGame } from "./jobRunner";
import { upscalerErrorCode } from "./errorCode";
import type { GameDetail, UpscalerChoice } from "./types";

/** Moves a Linux game to its Windows build and leaves the upscaler queued for when Steam has it. */
export async function moveToWindows(game: JobGame, choice: UpscalerChoice): Promise<boolean> {
  const ok = await setWindowsVersion(game.liveAppid, true).catch(() => false);
  recordUiEvent("upscalers", "windows_version", { appid: game.liveAppid, stage: "switch" }, ok);
  if (ok) queueForWindowsVersion(game, choice);
  return ok;
}

/** Ends the wait. A Proton the player had chosen is theirs, so only Panel's own change is undone. */
export async function backToLinux(game: JobGame): Promise<boolean> {
  cancelPendingInstall(game.appid);
  if (!movedToWindows(game.liveAppid)) return true;
  const ok = await setWindowsVersion(game.liveAppid, false).catch(() => false);
  recordUiEvent("upscalers", "windows_version", { appid: game.liveAppid, stage: "back" }, ok);
  return ok;
}

/** The upscaler is chosen here because a Linux build says nothing about what the Windows one supports. */
export async function windowsState(game: JobGame): Promise<WindowsState> {
  const state = await readWindowsState(game);
  if (state.state === "ready") recordUiEvent("upscalers", "windows_version", { appid: game.liveAppid, stage: "ready", build: state.choice.build });
  if (state.state === "over" && !state.unsure) recordUiEvent("upscalers", "windows_version", { appid: game.liveAppid, stage: "over", code: state.code ?? "left" }, false);
  return state;
}

async function readWindowsState(game: JobGame): Promise<WindowsState> {
  const details = await readAppDetails(game.liveAppid, 1200, false);
  if (!details) return { state: "waiting" };
  if (details.compatName && !usesProton(details)) return { state: "over", code: null };
  let detail: GameDetail;
  try {
    detail = await getUpscalersGame(game.appid);
  } catch (error) {
    // A memory card can take a moment to mount.
    return upscalerErrorCode(error) === "not_installed" ? { state: "over", code: null, unsure: true } : { state: "waiting" };
  }
  if (detail.updating) return { state: "waiting" };
  if (detail.native) return details.compatName ? { state: "waiting" } : { state: "over", code: null, unsure: true };
  if (!detail.analysis.target) return { state: "over", code: "no_exe", unsure: true };
  const overview = await getUpscalersOverview();
  const { build, model } = initialBuild(detail.preferred ?? overview.preferred, testedDefault(detail, game.appid, overview, null, false), false);
  const engine = overview.builds.find((b) => b.id === build)?.engine;
  if (detail.analysis.anti_cheat && !(engine && detail.analysis.anti_cheat_exempt?.includes(engine))) return { state: "over", code: "anti_cheat" };
  return { state: "ready", choice: { ...defaultChoice(build), model } };
}
