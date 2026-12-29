import { useCallback, useEffect, useState } from "react";
import { getUpscalerLaunchReceipt } from "../api";
import { parse, serialize, setEnv } from "../launch/compose";
import { readAppDetails, writeLaunchOptions } from "../launch/steamApi";
import { recordUiEvent } from "../system/uiEvents";
import { configuredLaunchTools } from "./launchTools";
import type { LaunchOverlay, LaunchReceipt } from "./launchOwnership";

const WRAPPERS = ["mako-run", "mako-launch", "mako-framegen"];
const PANEL_ENV = /^(?:pdc-[0-9]{1,20}|.+\/\.config\/panel-de-control\/mako\/[0-9]{1,20}(?:-panel)?\/(?:conf\.toml|launcher\.conf|vkBasalt\.conf))$/;

export function isMakoWrapper(token: string): boolean {
  return WRAPPERS.includes(token.replace(/^(["'])(.*)\1$/, "$2").split("/").pop() ?? "");
}

function makoLaunchOwnership(launch: string, receipt: LaunchReceipt | null | undefined, steamAppid?: string) {
  const wrappers = parse(launch, steamAppid).wrappers.filter(isMakoWrapper);
  const added = receipt?.wrappers.added ?? [];
  const owns = (token: string) => added.some((entry) => unquote(entry) === unquote(token));
  const managed = wrappers.some(owns);
  const leftover = configuredLaunchTools(launch, steamAppid).includes("Mako") && (!managed || wrappers.some((token) => !owns(token)));
  return { leftover, clearable: leftover && !managed };
}

export function hasMakoLeftover(launch: string, receipt: LaunchReceipt | null | undefined, steamAppid?: string): boolean {
  return makoLaunchOwnership(launch, receipt, steamAppid).leftover;
}

export function showMakoLeftover(isMako: boolean, hasProfile: boolean, leftover: boolean, foreignHdr: boolean | undefined): boolean {
  return !hasProfile && leftover && (isMako || !!foreignHdr);
}

const unquote = (value: string) => value.replace(/^(["'])(.*)\1$/, "$2");

/** For Steam shortcuts, the Mako profile carries the numeric launch identity. */
export function adoptedMakoReceipt(launch: string, appid: string, desired: LaunchOverlay, steamAppid?: string): LaunchReceipt | null {
  const parsed = parse(launch, steamAppid);
  if (parsed.malformed) return null;
  const env = parsed.envs.filter((entry) => entry.name.startsWith("MAKO_"));
  if (new Set(env.map((entry) => entry.name)).size !== env.length) return null;
  const config = unquote(env.find((entry) => entry.name === "MAKO_CONFIG")?.value ?? "");
  const match = config.match(/^(.+)\/\.config\/panel-de-control\/mako\/([0-9]{1,20})(-panel)?\/conf\.toml$/);
  if (!match) return null;
  const [, home, id, slot = ""] = match;
  if (!home.startsWith("/") || home.split("/").slice(1).some((part) => !part || part === "." || part === "..")) return null;
  const profile = `pdc-${id}`;
  const profileDir = `${home}/.config/panel-de-control/mako/${id}${slot}`;
  const launcher = `${profileDir}/launcher.conf`;
  if (Object.keys(desired.env ?? {}).length && (!desired.env?.MAKO_CONFIG || !desired.env.MAKO_PROFILE)) return null;
  if (!desired.env?.MAKO_PROFILE && id !== appid) return null;
  if (desired.env?.MAKO_CONFIG && unquote(desired.env.MAKO_CONFIG) !== config ||
      desired.env?.MAKO_PROFILE && unquote(desired.env.MAKO_PROFILE) !== profile ||
      desired.env?.MAKO_LAUNCH_CONFIG && unquote(desired.env.MAKO_LAUNCH_CONFIG) !== launcher) return null;
  const added = parsed.wrappers.filter(isMakoWrapper);
  const wrapperPrefix = `${home}/.local/share/panel-de-control/mako/`;
  const wrapper = added.length === 1 ? unquote(added[0]) : "";
  const bridge = wrapper === `${profileDir}/mako-launch` && desired.wrappers?.length === 1;
  if (!bridge && ![`${wrapperPrefix}4.6.0/bin/mako-launch`, `${wrapperPrefix}5/bin/mako-launch`].includes(wrapper)) return null;
  if (desired.wrappers?.length && !desired.wrappers.some((expected) => unquote(expected) === wrapper)) return null;
  const at = parsed.wrappers.indexOf(added[0]);
  if (parsed.wrappers[at + 1]?.startsWith("-")) return null;
  if (unquote(env.find((entry) => entry.name === "MAKO_PROFILE")?.value ?? "") !== profile ||
      !env.every((entry) => entry.name === "MAKO_CONFIG" || entry.name === "MAKO_PROFILE" ||
        entry.name === "MAKO_LAUNCH_CONFIG" && unquote(entry.value) === launcher)) return null;
  if (desired.env?.VKBASALT_CONFIG_FILE) {
    const shader = `${profileDir}/vkBasalt.conf`;
    if (unquote(desired.env.VKBASALT_CONFIG_FILE) !== shader) return null;
    for (const name of ["ENABLE_VKBASALT", "VKBASALT_CONFIG_FILE", "VKBASALT_CONFIG_RELOAD"]) {
      const entries = parsed.envs.filter(entry => entry.name === name);
      if (entries.length !== 1 || unquote(entries[0].value) !== (name === "VKBASALT_CONFIG_FILE" ? shader : "1")) return null;
      env.push(entries[0]);
    }
  }
  return {
    version: 1,
    env: env.map((entry) => ({ name: entry.name, before: null, applied: entry.value })),
    wrappers: { before: parsed.wrappers.filter((token) => token !== added[0]), applied: [...parsed.wrappers], added },
  };
}

/** The launch options without Mako's wrapper, its own flags and its variables; null when there is nothing safe to take out. */
export function withoutMako(launch: string, steamAppid?: string): string | null {
  let parsed = parse(launch, steamAppid);
  if (parsed.malformed) return null;
  const wrappers: string[] = [];
  let dropping = false;
  for (const token of parsed.wrappers) {
    if (isMakoWrapper(token)) { dropping = true; continue; }
    if (dropping && token.startsWith("-")) continue;
    dropping = false;
    wrappers.push(token);
  }
  parsed = { ...parsed, wrappers };
  for (const { name } of parsed.envs.filter((entry) => entry.name.startsWith("MAKO_"))) parsed = setEnv(parsed, name, null);
  const value = serialize(parsed);
  return value === serialize(parse(launch, steamAppid)) ? null : value;
}

/** Panel's Mako variables left without any Mako launcher, which do nothing except stop Panel from writing its own again. */
export function withoutOrphanMakoEnv(launch: string, receipt: LaunchReceipt | null | undefined, steamAppid?: string): string {
  const parsed = parse(launch, steamAppid);
  if (parsed.malformed || parsed.wrappers.some(isMakoWrapper)) return launch;
  const owned = new Set(receipt?.env.map((entry) => entry.name));
  const orphans = parsed.envs.filter((entry) => entry.name.startsWith("MAKO_") && !owned.has(entry.name) && PANEL_ENV.test(unquote(entry.value)));
  return orphans.length ? serialize(orphans.reduce((rest, entry) => setEnv(rest, entry.name, null), parsed)) : launch;
}

async function clearMakoLeftover(appid: string, liveAppid: number, isNonSteam: boolean): Promise<boolean> {
  const [details, receipt] = await Promise.all([readAppDetails(liveAppid), getUpscalerLaunchReceipt(appid, "mako")]);
  const steamAppid = isNonSteam ? undefined : String(liveAppid);
  const value = details && makoLaunchOwnership(details.launch, receipt, steamAppid).clearable ? withoutMako(details.launch, steamAppid) : null;
  let ok = false;
  if (value !== null && writeLaunchOptions(liveAppid, value, isNonSteam, true)) {
    // Steam takes a moment to hand the new options back.
    for (let attempt = 0; attempt < 6 && !ok; attempt++) {
      if (attempt) await new Promise((resolve) => setTimeout(resolve, 150));
      ok = (await readAppDetails(liveAppid, 400).catch(() => null))?.launch === value;
    }
  }
  recordUiEvent("upscalers", "mako_leftover_clear", { appid: liveAppid }, ok);
  return ok;
}

const NO_LEFTOVER = { leftover: false, clearable: false };

export function useMakoLeftover(appid: string, liveAppid: number, isNonSteam: boolean) {
  const [ownership, setOwnership] = useState(NO_LEFTOVER);
  const check = useCallback(async () => {
    try {
      const [details, receipt] = await Promise.all([readAppDetails(liveAppid), getUpscalerLaunchReceipt(appid, "mako")]);
      return details ? makoLaunchOwnership(details.launch, receipt, isNonSteam ? undefined : String(liveAppid)) : NO_LEFTOVER;
    } catch { return NO_LEFTOVER; }
  }, [appid, liveAppid, isNonSteam]);
  useEffect(() => {
    let alive = true;
    const refresh = () => { void check().then((next) => { if (alive) setOwnership(next); }); };
    setOwnership(NO_LEFTOVER);
    refresh();
    window.addEventListener("pdc-mako-changed", refresh);
    return () => { alive = false; window.removeEventListener("pdc-mako-changed", refresh); };
  }, [check]);
  const clear = useCallback(async () => {
    const ok = await clearMakoLeftover(appid, liveAppid, isNonSteam);
    setOwnership(await check());
    window.dispatchEvent(new Event("pdc-mako-changed"));
    if (!ok) throw new Error("launch_failed");
  }, [check, appid, liveAppid, isNonSteam]);
  return { ...ownership, clear };
}
