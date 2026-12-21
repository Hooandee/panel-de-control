import type { Consent } from "../system/productAnalytics";
import { moveOtherGames, prepareVersion, type LosslessVersion, type Migration, type SwitchPhase } from "./losslessSwitch";

/** A switch in progress: the option it sets up and its current step (null before the first one). */
export interface SwitchState { version: LosslessVersion; phase: SwitchPhase | null }

export const VERSION_NAMES: Record<LosslessVersion, string> = { lsfg4: "Lossless Scaling 4", mako4: "Mako 4.6 Lossless", lsfg3: "Lossless Scaling 3.1" };
const ENGINE_NAMES: Record<LosslessVersion, string> = { lsfg4: "lsfg-vk", mako4: "Mako 4.6", lsfg3: "lsfg-vk" };

/** The message for each way a switch can stop, wherever it was started from. */
export const SWITCH_ERRORS: Record<string, string> = {
  lsfg4_timeout: "up.switch.timeout", lsfg4_offline: "up.switch.offline", lsfg4_busy: "up.switch.busy", lsfg4_branch_stuck: "up.switch.stuck",
  lsfg_branch_failed: "up.switch.branchFailed", lsfg_branch_timeout: "up.switch.branchFailed", lsfg_branch_update_failed: "up.switch.branchFailed",
  lsfg_branch_unsupported: "up.switch.branchFailed", mako_arch: "up.mako.unsupported",
  lsfg4_engine_deferred: "up.engine.gameRunning", lsfg4_game_running: "up.engine.gameRunning", lsfg4_engine_failed: "up.engine.updateFailed",
  mako_update: "up.engine.updateFailed", lsfg_update: "up.engine.updateFailed", lsfg_foreign: "up.lsfg.foreign",
};

/** The button text for a switch's step, wherever it shows. */
export function switchStepText(t: (key: string, params?: Record<string, string>) => string, { version, phase }: SwitchState): string {
  // The games moved after the switch all go to Lossless Scaling 4, whichever option started it.
  const name = phase === "engine" ? ENGINE_NAMES[version] : VERSION_NAMES[phase === "migrate" ? "lsfg4" : version];
  return phase ? t(`up.switch.${phase}`, { name }) : t("up.activating");
}

let running: SwitchState | null = null;
const watchers = new Set<() => void>();
const publish = (state: SwitchState | null) => { running = state; watchers.forEach((watch) => watch()); };

/** The switch in progress anywhere in Panel, for every page to show and wait for. */
export const currentSwitch = () => running;
export function watchSwitch(watch: () => void): () => void {
  watchers.add(watch);
  return () => void watchers.delete(watch);
}

/**
 * The whole switch, one at a time across Panel: prepare `version`, `activate` the game it was picked in (the branch
 * goes back if that fails), then move the games still on Lossless Scaling 4 through Mako 5.9. It outlives the page
 * that started it, so closing the menu while Steam downloads doesn't undo it.
 */
export async function switchVersion(version: LosslessVersion, appid: string, activate: () => Promise<void>, consent: Consent): Promise<Migration> {
  if (running) throw new Error("lsfg4_busy");
  const onPhase = (phase: SwitchPhase) => publish({ version, phase });
  publish({ version, phase: null });
  try {
    const rollback = await prepareVersion(version, appid, onPhase);
    try {
      await activate();
    } catch (error) {
      await rollback();
      throw error;
    }
    onPhase("migrate");
    return await moveOtherGames(appid, consent);
  } finally {
    publish(null);
  }
}
