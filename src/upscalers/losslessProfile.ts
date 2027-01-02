import { setLsfgGame, type LsfgProfile } from "../api";
import { analyticsConsent, type Consent } from "../system/productAnalytics";
import { applyManagedLaunch } from "./managedLaunch";

const queues = new Map<string, Promise<unknown>>();
/** One writer per game: a profile and its launch options go together, so nobody writes from an answer read before. */
export function withLosslessLaunch<T>(appid: string, write: () => Promise<T>): Promise<T> {
  const turn = (queues.get(appid) ?? Promise.resolve()).then(write);
  queues.set(appid, turn.catch(() => undefined));
  return turn;
}

/** Writes or clears a game's lsfg-vk profile and its launch options, undoing the profile if Steam keeps the old ones. */
export const saveLosslessProfile = (appid: string, liveAppid: number, next: Partial<LsfgProfile> | null, previous: LsfgProfile | null, isNonSteam = false,
  { consent = analyticsConsent(), restoring = false }: { consent?: Consent; restoring?: boolean } = {}) => withLosslessLaunch(appid, async () => {
  const { env, running } = await setLsfgGame(appid, next);
  let pending = false;
  try {
    const applied = await applyManagedLaunch(appid, liveAppid, "lsfg", { env }, { isNonSteam, requireComplete: next !== null, consent, restoring });
    pending = !!applied.pending;
    if (!applied.ok) throw new Error("launch_failed");
    return { running: !!running, preserved: !!(applied.preserved.env.length || applied.preserved.wrappers.length) };
  } catch (error) {
    if (!pending || next === null) await setLsfgGame(appid, previous);
    throw error;
  }
});
