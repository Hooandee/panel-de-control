import { useCallback, useEffect, useState } from "react";
import { getUpscalerLaunchReceipt } from "../api";
import { parse, serialize, setEnv } from "../launch/compose";
import { readAppDetails, writeLaunchOptions } from "../launch/steamApi";
import { recordUiEvent } from "../system/uiEvents";
import { configuredLaunchTools } from "./launchTools";
import type { LaunchOverlay, LaunchReceipt } from "./launchOwnership";

const WRAPPERS = ["mako-run", "mako-launch", "mako-framegen"];
const ENVS = ["MAKO_CONFIG", "MAKO_PROFILE"];

export function isMakoWrapper(token: string): boolean {
  return WRAPPERS.includes(token.replace(/^(["'])(.*)\1$/, "$2").split("/").pop() ?? "");
}

/** Mako in the launch options that Panel did not put there: another tool's setup for this game. */
export function hasMakoLeftover(launch: string, receipt: LaunchReceipt | null | undefined): boolean {
  return !receipt?.wrappers.added.length && configuredLaunchTools(launch).includes("Mako");
}

/** The earlier-setup notice shows when Mako is picked, or whenever the leftover wrapper turns HDR on, whatever is picked. */
export function showMakoLeftover(isMako: boolean, hasProfile: boolean, leftover: boolean, foreignHdr: boolean | undefined): boolean {
  return !hasProfile && leftover && (isMako || !!foreignHdr);
}

const unquote = (value: string) => value.replace(/^(["'])(.*)\1$/, "$2");

/** Panel's own Mako options as a fresh receipt, or null unless every Mako part is exactly Panel's (shortcuts use their launch identity as id). */
export function adoptedMakoReceipt(launch: string, appid: string, desired: LaunchOverlay): LaunchReceipt | null {
  const parsed = parse(launch);
  if (parsed.malformed) return null;
  const env = parsed.envs.filter((entry) => entry.name.startsWith("MAKO_"));
  if (new Set(env.map((entry) => entry.name)).size !== env.length) return null;
  const config = unquote(env.find((entry) => entry.name === "MAKO_CONFIG")?.value ?? "");
  const match = config.match(/^(.+)\/\.config\/panel-de-control\/mako\/([0-9]{1,20})(-panel)?\/conf\.toml$/);
  if (!match) return null;
  const [, home, id, slot = ""] = match;
  if (!home.startsWith("/") || home.split("/").slice(1).some((part) => !part || part === "." || part === "..")) return null;
  const profile = `pdc-${id}`;
  const launcher = `${home}/.config/panel-de-control/mako/${id}${slot}/launcher.conf`;
  if (Object.keys(desired.env ?? {}).length && (!desired.env?.MAKO_CONFIG || !desired.env.MAKO_PROFILE)) return null;
  if (/^[0-9]{1,20}$/.test(appid) ? id !== appid : unquote(desired.env?.MAKO_PROFILE ?? "") !== profile) return null;
  if (desired.env?.MAKO_CONFIG && unquote(desired.env.MAKO_CONFIG) !== config ||
      desired.env?.MAKO_PROFILE && unquote(desired.env.MAKO_PROFILE) !== profile ||
      desired.env?.MAKO_LAUNCH_CONFIG && unquote(desired.env.MAKO_LAUNCH_CONFIG) !== launcher) return null;
  const added = parsed.wrappers.filter(isMakoWrapper);
  const wrapperPrefix = `${home}/.local/share/panel-de-control/mako/`;
  const wrapper = added.length === 1 ? unquote(added[0]) : "";
  if (!wrapper.startsWith(wrapperPrefix) || !["4.6.0/bin/mako-launch", "5/bin/mako-launch"].includes(wrapper.slice(wrapperPrefix.length))) return null;
  const at = parsed.wrappers.indexOf(added[0]);
  if (parsed.wrappers[at + 1]?.startsWith("-")) return null;
  if (unquote(env.find((entry) => entry.name === "MAKO_PROFILE")?.value ?? "") !== profile ||
      !env.every((entry) => entry.name === "MAKO_CONFIG" || entry.name === "MAKO_PROFILE" ||
        entry.name === "MAKO_LAUNCH_CONFIG" && unquote(entry.value) === launcher)) return null;
  return {
    version: 1,
    env: env.map((entry) => ({ name: entry.name, before: null, applied: entry.value })),
    wrappers: { before: parsed.wrappers.filter((token) => token !== added[0]), applied: [...parsed.wrappers], added },
  };
}

/** The launch options without Mako's wrapper, its own flags and its variables; null when there is nothing safe to take out. */
export function withoutMako(launch: string): string | null {
  let parsed = parse(launch);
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
  for (const name of ENVS) parsed = setEnv(parsed, name, null);
  const value = serialize(parsed);
  return value === serialize(parse(launch)) ? null : value;
}

export async function clearMakoLeftover(liveAppid: number, isNonSteam: boolean): Promise<boolean> {
  const details = await readAppDetails(liveAppid);
  const value = details ? withoutMako(details.launch) : null;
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

export function useMakoLeftover(appid: string, liveAppid: number, isNonSteam: boolean) {
  const [leftover, setLeftover] = useState(false);
  const check = useCallback(async () => {
    try {
      const [details, receipt] = await Promise.all([readAppDetails(liveAppid), getUpscalerLaunchReceipt(appid, "mako")]);
      return !!details && hasMakoLeftover(details.launch, receipt);
    } catch { return false; }
  }, [appid, liveAppid]);
  useEffect(() => {
    let alive = true;
    const refresh = () => { void check().then((next) => { if (alive) setLeftover(next); }); };
    setLeftover(false);
    refresh();
    window.addEventListener("pdc-mako-changed", refresh);
    return () => { alive = false; window.removeEventListener("pdc-mako-changed", refresh); };
  }, [check]);
  const clear = useCallback(async () => {
    const ok = await clearMakoLeftover(liveAppid, isNonSteam);
    setLeftover(await check());
    window.dispatchEvent(new Event("pdc-mako-changed"));
    if (!ok) throw new Error("launch_failed");
  }, [check, liveAppid, isNonSteam]);
  return { leftover, clear };
}
