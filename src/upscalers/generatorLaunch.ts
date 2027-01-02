import { envToken, getEnv, parse, replaceWords, serialize, setEnv, tokenize, unreadableCause, type Parsed } from "../launch/compose";
import { repairCommands } from "../launch/repairCommands";
import { LAYER_LIST, looksRunnable, planLaunchOverlay, type GeneratorOwner, type GeneratorPart, type GeneratorParts, type LaunchOverlay, type LaunchOverlayPlan, type LaunchReceipt } from "./launchOwnership";

/**
 * Lossless Scaling and Mako share one record of a game's launch options: what was there before Panel, and what each of
 * them asks for now. Every change starts again from what was there before, so nothing depends on the order they were
 * turned on and off in. What the user or another plugin wrote for the same job gives way meanwhile and then comes back.
 */
export const EMPTY_RECEIPT: LaunchReceipt = { version: 1, env: [], wrappers: { before: [], applied: [], added: [] } };

const unquote = (value: string) => value.replace(/^(["'])(.*)\1$/, "$2");
const PANEL_PROFILE = /^pdc-\d+$/;
const PANEL_WRAPPER = /\/\.(?:local\/share|config)\/panel-de-control\/mako\//;
const SWITCHES = ["PDC_LOSSLESS", "DISABLE_LSFGVK", "DISABLE_LSFG", "ENABLE_GAMESCOPE_WSI", "DXVK_HDR"];
/** Options with a use of their own: Panel's only with the value it writes. */
const PANEL_VALUES: Record<string, RegExp> = {
  VK_LOADER_LAYERS_ENABLE: /^(?:VK_LAYER_FROG_gamescope_wsi\w*,?)+$/, MESA_VK_WSI_PRESENT_MODE: /^fifo$/,
};
/** Mako's for the games Mesa hides the GPU's vendor from. */
const isMakoVendor = (name: string, value: string) => name === "force_vk_vendor" && value === "-1";
export const isPanelWrapper = (token: string) => PANEL_WRAPPER.test(unquote(token));
/** Panel's own variables, receipt or not. Lossless Scaling's plain switches only next to a profile of Panel's. */
const isPanelEnv = (name: string, value: string, found: (name: string) => string | null) => PANEL_PROFILE.test(unquote(value))
  || value.includes("/panel-de-control/") || ((SWITCHES.includes(name) || PANEL_VALUES[name]?.test(value)) && PANEL_PROFILE.test(unquote(found("LSFGVK_PROFILE") ?? "")))
  || (isMakoVendor(name, value) && PANEL_PROFILE.test(unquote(found("MAKO_PROFILE") ?? "")));
const OWNED: Record<GeneratorOwner, (name: string) => boolean> = {
  lsfg: (name) => name.startsWith("LSFG") || SWITCHES.includes(name) || name in PANEL_VALUES,
  mako: (name) => name.startsWith("MAKO_") || name === "VKBASALT_CONFIG_FILE" || name === "force_vk_vendor",
};

/** The parts whose options go in: only one generates, and Mako's scaling can go next to Lossless Scaling. */
function running(parts: GeneratorParts, generator?: GeneratorOwner): GeneratorPart[] {
  const { lsfg, mako } = parts;
  if (lsfg && mako?.generates) return [generator === "lsfg" ? lsfg : mako];
  return [lsfg, mako].filter((part) => part !== undefined);
}

function overlayOf(parts: GeneratorPart[]): LaunchOverlay {
  const env = Object.assign({}, ...parts.map((part) => part.env)) as Record<string, string>;
  return {
    env, wrappers: parts.flatMap((part) => part.wrappers), replaceEnv: Object.keys(env),
    // Another tool's frame generation stays while Mako only scales.
    replaceWrappers: !parts.length ? [] : parts.some((part) => part.generates) ? ["mako", "lsfg"] : ["mako"],
    ownEnv: isPanelEnv, ownWrapper: isPanelWrapper,
  };
}

/** Panel's options without a receipt that says so, for a generator that is off: left there they would keep running it. */
function withoutLeftovers(parsed: Parsed, owner: GeneratorOwner): Parsed {
  const found = (name: string) => getEnv(parsed, name);
  const envs = parsed.envs.filter(({ name, value }) => !(OWNED[owner](name) && isPanelEnv(name, value, found)));
  const wrappers = owner === "mako" ? parsed.wrappers.filter((_token, at, all) => {
    for (let own = at; own >= 0; own--) {
      if (isPanelWrapper(all[own])) return false;
      if (!all[own].startsWith("-")) break;
    }
    return true;
  }) : parsed.wrappers;
  const shaders = owner === "mako" && getEnv(parsed, "VKBASALT_CONFIG_FILE") !== null && !envs.some(({ name }) => name === "VKBASALT_CONFIG_FILE");
  const rest = { ...parsed, envs, wrappers };
  return shaders ? ["ENABLE_VKBASALT", "VKBASALT_CONFIG_RELOAD"].reduce((left, name) => setEnv(left, name, null), rest) : rest;
}

/** The record with `owner` turned on with `part`, or off. A `refresh` brings its options up to date without giving it the turn. */
export function withPart(receipt: LaunchReceipt | null, owner: GeneratorOwner, part: GeneratorPart | null, refresh = false): Pick<LaunchReceipt, "parts" | "generator"> {
  const { [owner]: _, ...others } = receipt?.parts ?? {};
  const parts: GeneratorParts = part ? { ...others, [owner]: part } : others;
  const generator = part?.generates && !(refresh && receipt?.generator) ? owner : receipt?.generator;
  return { parts, ...(generator && parts[generator] ? { generator } : {}) };
}

const SAFE_WORD = /^[^\s"'`$\\;&|<>()*?~%]+$/;
/** What `insideCommand` writes, right before the game's own command. */
const INSIDE = /(?<=^|[\s"'(])env (?:[A-Za-z_]\w*=[^\s"']+ )+(?:[^\s"']*\/panel-de-control\/[^\s"']* )*(?=%command%)/g;
/** The game goes as parameters of a script, which may count them: nothing can be put in front. */
const SCRIPT_PARAMETER = /\s-c\s+(?:"[^"]*"|'[^']*')[^;&|]*%command%/;
const MAKO_TRACE = /MAKO_\w+=\S*pdc-|\/panel-de-control\/mako\//;
/** Only Panel's words go: what the user wrote in that same `env` stays. */
const withoutInside = (launch: string, parts: GeneratorParts = {}) => launch.replace(INSIDE, (words) => {
  const [, ...tokens] = words.trim().split(" ");
  // Nothing of Panel's here: whatever looks alike is the user's.
  if (!tokens.some((token) => token === "PDC_LOSSLESS=1" || isPanelWrapper(token) || PANEL_PROFILE.test(token.slice(token.indexOf("=") + 1)))) return words;
  const values = new Map(tokens.filter((token) => token.includes("=")).map((token): [string, string] => [token.slice(0, token.indexOf("=")), token.slice(token.indexOf("=") + 1)]));
  const written = Object.values(parts).flatMap((part) => [...Object.entries(part.env).map(([name, value]) => envToken(name, value)), ...part.wrappers]);
  const kept = tokens.filter((token) => {
    const name = token.slice(0, token.indexOf("="));
    return !written.includes(token) && !(values.has(name) ? isPanelEnv(name, token.slice(name.length + 1), (other) => values.get(other) ?? null) : isPanelWrapper(token));
  }).flatMap((token) => {
    if (!token.startsWith(`${LAYER_LIST}=`) || !tokens.includes("PDC_LOSSLESS=1")) return [token];
    const layers = token.slice(LAYER_LIST.length + 1).split(",").filter((layer) => !PANEL_VALUES[LAYER_LIST].test(layer));
    return layers.length ? [envToken(LAYER_LIST, layers.join(","))] : [];
  });
  return kept.join(" ") === tokens.join(" ") ? words : kept.length ? `env ${kept.join(" ")} ` : "";
});

/** Launch options that can't be taken apart (`sh -c "…"`, `cd …; …`) stay letter by letter: Panel's go through `env` next
 *  to the game's own command, wherever that is, so they also win over anything written before it. */
function insideCommand(launch: string, parts: GeneratorPart[], appid?: string): string | null {
  const { env, wrappers } = overlayOf(parts);
  const words = [...Object.entries(env ?? {}).map(([name, value]) => envToken(name, value)), ...wrappers ?? []];
  if (["open_quote", "line_break", "several_commands"].includes(unreadableCause(launch, appid)) || !launch.includes("%command%") || SCRIPT_PARAMETER.test(launch)
    || !words.every((word) => SAFE_WORD.test(word))) return null;
  return launch.replace("%command%", () => `env ${words.join(" ")} %command%`);
}

function planUnreadable(launch: string, receipt: LaunchReceipt | null, next: Pick<LaunchReceipt, "parts" | "generator">, appid?: string): LaunchOverlayPlan | null {
  const parts = running(next.parts ?? {}, next.generator);
  const retired = receipt?.wrappers.before.filter((token) => !receipt.wrappers.applied.includes(token)) ?? [];
  const words = [
    ...(receipt?.env ?? []).map((entry): [string, string] => [envToken(entry.name, entry.applied), entry.before === null ? "" : envToken(entry.name, entry.before)]),
    ...(receipt?.wrappers.added ?? []).map((token): [string, string] => [token, ""]),
  ].filter(([word]) => launch.includes(word));
  if (words.length && retired.length) words.push(["%command%", [...retired, "%command%"].join(" ")]);
  const left = replaceWords(launch, words);
  // Without its profile Lossless Scaling does nothing, whatever is left written; Mako's launcher would still run.
  if (!parts.length && MAKO_TRACE.test(left ?? launch)) return null;
  const value = parts.length ? insideCommand(left ?? launch, parts, appid) : left ?? launch;
  return value === null ? null : {
    value, preserved: { env: [], wrappers: [] }, restoredMissing: 0,
    receipt: { ...EMPTY_RECEIPT, ...(Object.keys(next.parts ?? {}).length ? next : {}) },
  };
}

/** A generator of Panel's caught between two %command% could be neither changed nor turned off. */
const hasPanelGenerator = (launch: string) => tokenize(launch.slice(0, launch.lastIndexOf("%command%"))).tokens.some((token) =>
  /^(?:LSFGVK_PROFILE|LSFG_PROCESS|MAKO_PROFILE)=(["']?)pdc-\d+\1$/.test(token) || (isPanelWrapper(token) && looksRunnable(token) && !token.includes("=")));

function planAround(written: string, receipt: LaunchReceipt | null, next: Pick<LaunchReceipt, "parts" | "generator">, appid?: string, restoreMissing = false): LaunchOverlayPlan | null {
  const parts = next.parts ?? {};
  // With a receipt of what it wrote around the command, Panel wrote nothing inside.
  const recorded = !!(receipt?.env.length || receipt?.wrappers.added.length);
  const outside = recorded ? written : withoutInside(written, receipt?.parts);
  const parsed = parse(outside, appid);
  if (parsed.malformed) return planUnreadable(outside, receipt, next, appid);
  // Next to a profile of Panel's without a record, this one is Panel's too: left there, HDR would stay off.
  const hidesHdr = !recorded && getEnv(parsed, "DXVK_HDR") === "0" && PANEL_PROFILE.test(unquote(getEnv(parsed, "LSFGVK_PROFILE") ?? ""));
  const launch = hidesHdr ? serialize(setEnv(parsed, "DXVK_HDR", null)) : outside;
  const plan = planLaunchOverlay(launch, overlayOf(running(parts, next.generator)), receipt, [], appid, restoreMissing);
  if (!plan) return null;
  const read = parse(plan.value, appid);
  const clean = (["lsfg", "mako"] as const).reduce((left, owner) => parts[owner] ? left : withoutLeftovers(left, owner), read);
  const changed = clean.envs.length !== read.envs.length || clean.wrappers.length !== read.wrappers.length;
  const value = changed ? serialize(clean) : plan.value;
  const { env, wrappers } = plan.receipt;
  return {
    ...plan, value,
    preserved: { env: plan.preserved.env.filter((name) => getEnv(clean, name) !== null), wrappers: plan.preserved.wrappers.filter((token) => clean.wrappers.includes(token)) },
    receipt: { version: 1, env, wrappers: changed ? { ...wrappers, before: wrappers.before.filter((token) => !isPanelWrapper(token)), applied: clean.wrappers } : wrappers, ...(Object.keys(parts).length ? next : {}) },
  };
}

export function planGenerators(written: string, receipt: LaunchReceipt | null, next: Pick<LaunchReceipt, "parts" | "generator">, appid?: string, restoreMissing = false): LaunchOverlayPlan | null {
  const plan = planAround(written, receipt, next, appid, restoreMissing);
  // Turned off, its options may still be there.
  const left = !!plan && !Object.keys(next.parts ?? {}).length && hasPanelGenerator(plan.value);
  if ((plan && !left) || !hasPanelGenerator(written)) return plan;
  const { before = [], applied = [], added = [] } = receipt?.wrappers ?? {};
  const launchers = [...before, ...applied, ...added];
  const repaired = repairCommands(written, appid, (word) => isPanelWrapper(word) || launchers.includes(word));
  return repaired === null ? plan : planAround(repaired, receipt, next, appid, restoreMissing) ?? plan;
}

/** The record both generators share, from the one each of them kept in an earlier Panel. */
export function mergedReceipts(launch: string, lsfg: LaunchReceipt | null, mako: LaunchReceipt | null, appid?: string, makoGenerates = !(lsfg?.env.length || lsfg?.wrappers.added.length)): LaunchReceipt | null {
  const active = (receipt: LaunchReceipt | null) => receipt && (receipt.env.length || receipt.wrappers.added.length) ? receipt : null;
  const old = { lsfg: active(lsfg), mako: active(mako) };
  const both = [old.lsfg, old.mako].filter((receipt) => receipt !== null);
  if (!both.length) return null;
  const written = parse(launch, appid);
  const original = parse(both.reduce((left, receipt) => planLaunchOverlay(left, {}, receipt, [], appid)?.value ?? left, launch), appid);
  const known = written.malformed ? both[0].wrappers : { before: original.wrappers, applied: written.wrappers };
  const part = (receipt: LaunchReceipt, generates: boolean): GeneratorPart => ({
    env: Object.fromEntries(receipt.env.map(({ name, applied }) => [name, applied])), wrappers: receipt.wrappers.added, generates,
  });
  return {
    version: 1,
    ...(both.some((receipt) => receipt.pending) ? { pending: true } : {}),
    parts: { ...(old.lsfg ? { lsfg: part(old.lsfg, true) } : {}), ...(old.mako ? { mako: part(old.mako, makoGenerates && !old.lsfg) } : {}) },
    ...(old.lsfg || makoGenerates ? { generator: old.lsfg ? "lsfg" as const : "mako" as const } : {}),
    env: [...new Map(both.flatMap((receipt) => receipt.env).map((entry) => [entry.name, { ...entry, before: written.malformed ? entry.before : getEnv(original, entry.name) }])).values()],
    wrappers: { ...known, added: both.flatMap((receipt) => receipt.wrappers.added) },
  };
}

/** Each wrapper with its own parameters: `taskset -c mako-launch 0,1` is not `mako-launch taskset -c 0,1`. */
const withParameters = (wrappers: string[]) => wrappers.reduce<string[]>((groups, token) =>
  looksRunnable(token) || !groups.length ? [...groups, token] : [...groups.slice(0, -1), `${groups[groups.length - 1]} ${token}`], []);

/** The same options in another order: a tool, or Steam's own page, adds its own after Panel's. */
function sameOptions(one: string, other: string, appid?: string): boolean {
  const [a, b] = [one, other].map((launch) => {
    const parsed = parse(launch, appid);
    return JSON.stringify(parsed.malformed ? launch : { ...parsed, raw: "", envs: parsed.envs.map(({ name, value }) => `${name}=${value}`).sort(), wrappers: withParameters(parsed.wrappers).sort() });
  });
  return a === b;
}

/** Whether another tool shares, overwrote or removed what an active generator needs in the launch options. */
export function generatorLaunchBroken(launch: string, receipt: LaunchReceipt | null, owner: GeneratorOwner, appid?: string): boolean {
  const plan = planGenerators(launch, receipt, receipt ?? {}, appid);
  // Launch options Panel can't write into are reported when something is saved.
  if (!plan) return false;
  return !receipt?.parts?.[owner] || !!receipt.pending || (plan.value !== launch && !sameOptions(plan.value, launch, appid));
}
