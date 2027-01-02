import { readAppDetails } from "../launch/steamApi";
import { generatorLaunchBroken } from "./generatorLaunch";
import { readGeneratorReceipt } from "./managedLaunch";
import type { GeneratorOwner } from "./launchOwnership";

export async function needsGeneratorRepair(appid: string, liveAppid: number, isNonSteam: boolean, owner: GeneratorOwner): Promise<boolean> {
  const details = await readAppDetails(liveAppid);
  if (!details || details.launchKnown === false) return false;
  const steamAppid = isNonSteam ? undefined : appid;
  return generatorLaunchBroken(details.launch, await readGeneratorReceipt(appid, details.launch, steamAppid), owner, steamAppid);
}

/** The generator the game starts with, from its launch options: a change cut short leaves the record behind them. */
export async function generatorInUse(liveAppid: number): Promise<GeneratorOwner | null> {
  const details = await readAppDetails(liveAppid);
  if (!details || details.launchKnown === false) return null;
  return /\bLSFGVK_PROFILE=["']?pdc-\d/.test(details.launch) ? "lsfg" : /\bMAKO_PROFILE=["']?pdc-\d/.test(details.launch) ? "mako" : null;
}
