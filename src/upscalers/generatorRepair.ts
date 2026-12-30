import { readAppDetails } from "../launch/steamApi";
import { generatorLaunchBroken } from "./generatorLaunch";
import { readGeneratorReceipt } from "./managedLaunch";
import type { GeneratorOwner } from "./launchOwnership";

async function readLaunch(appid: string, liveAppid: number, isNonSteam: boolean) {
  const details = await readAppDetails(liveAppid);
  if (!details || details.launchKnown === false) return null;
  const steamAppid = isNonSteam ? undefined : appid;
  return { launch: details.launch, steamAppid, receipt: await readGeneratorReceipt(appid, details.launch, steamAppid) };
}

export async function needsGeneratorRepair(appid: string, liveAppid: number, isNonSteam: boolean, owner: GeneratorOwner): Promise<boolean> {
  const read = await readLaunch(appid, liveAppid, isNonSteam);
  return !!read && generatorLaunchBroken(read.launch, read.receipt, owner, read.steamAppid);
}

/** The generator the game starts with. */
export const generatorInUse = async (appid: string, liveAppid: number, isNonSteam: boolean): Promise<GeneratorOwner | null> =>
  (await readLaunch(appid, liveAppid, isNonSteam))?.receipt?.generator ?? null;
