export interface LaunchReceipt {
  version: 1;
  pending?: boolean;
  recipe?: { args: string[]; overrides: string[]; command: boolean };
  /** What each of Panel's generators asked for, in the one record they share. */
  parts?: GeneratorParts;
  /** The one that generates when both could: the last one turned on. The other waits until that one is turned off. */
  generator?: GeneratorOwner;
  env: { name: string; before: string | null; applied: string }[];
  wrappers: { before: string[]; applied: string[]; added: string[] };
}

export type GeneratorOwner = "lsfg" | "mako";
export interface GeneratorPart { env: Record<string, string>; wrappers: string[]; generates: boolean }
export type GeneratorParts = Partial<Record<GeneratorOwner, GeneratorPart>>;

export interface LaunchOverlay {
  env?: Record<string, string>;
  wrappers?: string[];
  /** Of one of Panel's generators: whether it makes frames or, Mako's scaling, only goes next to the one that does. */
  generates?: boolean;
  /** Variables Panel's own replace, whoever wrote them; the previous value comes back with the receipt. */
  replaceEnv?: string[];
  /** Another tool's wrappers, by name, that give way while Panel's launch options apply. */
  replaceWrappers?: string[];
  /** What an earlier Panel left without a receipt: it is never kept as somebody else's value to put back. */
  ownEnv?: (name: string, value: string, found: (name: string) => string | null) => boolean;
  ownWrapper?: (token: string) => boolean;
}

export interface LaunchOverlayPlan {
  value: string;
  receipt: LaunchReceipt;
  preserved: { env: string[]; wrappers: string[] };
  restoredMissing: number;
}

function equal(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((value, i) => value === b[i]);
}

const KNOWN_WRAPPERS = ["env", "gamemoderun", "mangohud", "gamescope", "prime-run", "obs-gamecapture", "obs-vkcapture", "strangle", "libstrangle", "taskset", "nice", "ionice", "chrt", "systemd-inhibit", "bash", "sh", "lsfg", "mako-run", "game-performance", "gamemode", "dlss-swapper", "zink-run", "nvidia-offload"];
const INTERPRETER = /^(?:\/(?:usr\/)?bin\/)?(?:ba|z|da)?sh$/;
export const looksRunnable = (token: string) => (/[/~$=]/.test(token) && !/\.(?:toml|conf|json|ini|cfg|ya?ml|txt|log)["']?$/i.test(token)) || KNOWN_WRAPPERS.includes(token);

/** The wrappers without the ones that match nor their options. A bare word after `--option` is its value: left behind,
 *  it would be run as a program and the game would not start; so would the game itself after a `bash` left alone. */
function withoutWrappers(wrappers: string[], matches: (token: string) => boolean): string[] {
  let dropping = false;
  return wrappers.filter((token, at) => {
    if (INTERPRETER.test(token) && at + 1 < wrappers.length && matches(wrappers[at + 1])) return false;
    if (dropping && token === "--") {
      // What follows is another program, not an option of the one that goes.
      dropping = false;
      return false;
    }
    const value = dropping && /^--?[^=]+$/.test(wrappers[at - 1] ?? "") && !looksRunnable(token);
    dropping = matches(token) || (dropping && (token.startsWith("-") || value));
    return !dropping;
  });
}

/** Takes out the wrappers Panel added wherever they now sit; one the user gave its own options stays theirs. */
function withoutOwnedWrappers(current: string[], added: string[]): { wrappers: string[]; customized: string[]; missing: string[] } {
  let wrappers = [...current];
  const customized: string[] = [];
  const missing: string[] = [];
  for (const token of added) {
    const at = wrappers.indexOf(token);
    if (at < 0) missing.push(token);
    else if (wrappers[at + 1]?.startsWith("-")) customized.push(token);
    else wrappers = [...wrappers.slice(0, at), ...wrappers.slice(at + 1)];
  }
  return { wrappers, customized, missing };
}

export function wrapperFamily(token: string, appid?: string): string {
  if (appid === SKYRIM_STEAM_APP_ID && token === SKSE_WRAPPER) return token;
  const parts = token.replace(/^(["'])(.*)\1$/, "$2").split("/");
  const name = parts[parts.length - 1];
  return ["mako-run", "mako-launch", "mako-framegen"].includes(name) ? "mako" : name;
}

function assign(parsed: Parsed, name: string, value: string | null): Parsed {
  if (value === null || getEnv(parsed, name) === null) return setEnv(parsed, name, value);
  return { ...parsed, envs: parsed.envs.map((e) => e.name === name ? { name, value } : e) };
}

/** A variable written twice reaches the game with its last value: only that one is left to work on. */
function lastValues(parsed: Parsed, names: Iterable<string>): Parsed {
  const wanted = new Set(names);
  return { ...parsed, envs: parsed.envs.filter((entry, at) => !wanted.has(entry.name) || !parsed.envs.slice(at + 1).some((later) => later.name === entry.name)) };
}

function validEnv(name: string, value: string): boolean {
  if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(name)) return false;
  const parsed = parse(`${name}=${value} %command%`);
  return !parsed.malformed && parsed.envs.length === 1 && parsed.envs[0].value === value && !parsed.wrappers.length && !parsed.suffix.length;
}

/** A list the user already fills keeps what it had: Panel's go after. */
export const LAYER_LIST = "VK_LOADER_LAYERS_ENABLE";
function joined(name: string, before: string | null, applied: string): string {
  if (name !== LAYER_LIST || !before) return applied;
  const had = before.replace(/["']/g, "").split(",");
  const value = [before, ...applied.split(",").filter((layer) => !had.includes(layer))].join(",");
  return validEnv(name, value) ? value : applied;
}

/** That list, edited by the user since, without what Panel added; `undefined` when nothing of Panel's is in it. */
function separated({ name, before, applied }: LaunchReceipt["env"][number], current: string | null): string | null | undefined {
  if (name !== LAYER_LIST || current === null) return undefined;
  const items = (value: string | null) => (value ?? "").replace(/["']/g, "").split(",").filter(Boolean);
  const had = items(before), added = items(applied).filter((layer) => !had.includes(layer));
  const left = items(current).filter((layer) => !added.includes(layer));
  if (left.length === items(current).length) return undefined;
  const value = left.join(",");
  return !value ? null : validEnv(name, value) ? value : undefined;
}

function validWrapper(token: string, appid?: string): boolean {
  const parsed = parse(`${token} %command%`, appid);
  return !parsed.malformed && !parsed.envs.length && equal(parsed.wrappers, [token]) && !parsed.suffix.length;
}

export type GeUpgrade = "PROTON_FSR4_UPGRADE" | "PROTON_MLFG_UPGRADE";

export const GE_OVERLAP_KEYS: GeUpgrade[] = ["PROTON_FSR4_UPGRADE", "PROTON_MLFG_UPGRADE"];

export function readableGeLaunch(launch: string, requested: GeUpgrade[], appid?: string): boolean {
  const parsed = parse(launch, appid);
  return !parsed.malformed && requested.every((key) => !parsed.wrappers.some((token) => token.includes(`${key}=`)));
}

export interface GeLaunchPlan {
  requested: GeUpgrade[];
  expected: Partial<Record<GeUpgrade, string>>;
  owned?: GeUpgrade[];
}

export function geUpgradesFor(choice: { build: string; fg?: string }): GeUpgrade[] {
  const keys: GeUpgrade[] = [];
  if (choice.build.startsWith("fsr-4")) keys.push("PROTON_FSR4_UPGRADE");
  if (choice.fg === "on" && !choice.build.endsWith("-dll") && !choice.build.startsWith("hlx-") && !choice.build.startsWith("proton-")) {
    keys.push("PROTON_MLFG_UPGRADE");
  }
  return keys;
}

function geActive(value: string | null): value is string {
  return value !== null && !/^(?:0|(["'])0?\1)?$/.test(value);
}

export function geOverlaps(launch: string, requested: GeUpgrade[], previous: LaunchReceipt | null, appid?: string) {
  const parsed = lastValues(parse(launch, appid), requested);
  return requested.flatMap((name) => {
    const current = getEnv(parsed, name);
    const prior = previous?.env.find((entry) => entry.name === name && entry.applied === current);
    const before = prior ? prior.before : current;
    return geActive(before) ? [{ name, value: before, owned: !!prior }] : [];
  });
}

export function geLaunchOverlay(launch: string, desired: LaunchOverlay, previous: LaunchReceipt | null, plan: GeLaunchPlan, appid?: string): LaunchOverlay | null {
  if (!readableGeLaunch(launch, plan.requested, appid)) return null;
  const overlaps = geOverlaps(launch, plan.requested, previous, appid);
  if (overlaps.some(({ name, value, owned }) => plan.expected[name] !== value || (!owned && plan.owned?.includes(name)))) return null;
  const names = overlaps.map(({ name }) => name);
  return {
    ...desired,
    env: { ...desired.env, ...Object.fromEntries(names.map((name) => [name, "0"])) },
    replaceEnv: [...(desired.replaceEnv ?? []), ...names],
  };
}

/** Receipts persist private ownership intent; they do not prove Steam applied a write. Never include them in diagnostics. */
export function planLaunchOverlay(launch: string, desired: LaunchOverlay, previous?: LaunchReceipt | null, restoreEnv: LaunchReceipt["env"] = [], appid?: string, restoreMissing = false): LaunchOverlayPlan | null {
  let parsed = parse(launch, appid);
  if (parsed.malformed) return null;
  parsed = lastValues(parsed, [...Object.keys(desired.env ?? {}), ...[...(previous?.env ?? []), ...restoreEnv].map((entry) => entry.name)]);
  // Executable replacement needs its environment before %command%. Unifideck places it after the game ID.
  if (appid === SKYRIM_STEAM_APP_ID && parsed.envAfter && (desired.env?.PDC_LAUNCH_EXE || desired.wrappers?.includes(SKSE_WRAPPER))) return null;
  if (Object.entries(desired.env ?? {}).some(([name, value]) => !validEnv(name, value)) || (desired.wrappers ?? []).some((token) => !validWrapper(token, appid))) return null;
  const preserved: LaunchOverlayPlan["preserved"] = { env: [], wrappers: [] };
  let restoredMissing = 0;
  if (previous) {
    if (previous.version !== 1 || previous.env.some((e) => !validEnv(e.name, e.applied) || (e.before !== null && !validEnv(e.name, e.before)))) return null;
    // A change cut short may have left the options as they were before it: Panel's, with the values of then. Once any of
    // the new ones is there, an old value is the user's.
    const written = parsed;
    const then = previous.pending ? Object.values(previous.parts ?? {}) : [];
    const arrived = previous.env.some(({ name, before, applied }) => before !== applied && !then.some(({ env }) => env[name] === applied) && getEnv(written, name) === applied);
    for (const entry of previous.env) {
      const current = getEnv(parsed, entry.name);
      const interrupted = !arrived && then.some(({ env }) => env[entry.name] === current);
      const left = separated(entry, current);
      if (current === entry.applied || interrupted) parsed = assign(parsed, entry.name, entry.before);
      else if (left !== undefined) parsed = assign(parsed, entry.name, left);
      else if (restoreMissing && current === null && entry.before === null && desired.env?.[entry.name] !== undefined) restoredMissing++;
      else if (!previous.pending || current !== entry.before) preserved.env.push(entry.name);
    }
    if (previous.wrappers.added.length || previous.wrappers.before.length > previous.wrappers.applied.length) {
      if (equal(parsed.wrappers, previous.wrappers.applied)) parsed = { ...parsed, wrappers: [...previous.wrappers.before] };
      else {
        const { wrappers: left, customized, missing } = withoutOwnedWrappers(parsed.wrappers, previous.wrappers.added);
        // Another tool's wrapper Panel had retired comes back even if the user has touched the options since.
        // Not next to Panel's own of the same kind, which now does that job.
        const retired = previous.wrappers.before.filter((token) => !previous.wrappers.applied.includes(token));
        const back = withoutWrappers(retired, (token) => !token.startsWith("-")
          && left.some((other) => wrapperFamily(other, appid) === wrapperFamily(token, appid)));
        const wrappers = [...back, ...left];
        parsed = { ...parsed, wrappers };
        preserved.wrappers.push(...customized);
        for (const token of missing) {
          if (restoreMissing && desired.wrappers?.some((target) => wrapperFamily(target, appid) === wrapperFamily(token, appid))) restoredMissing++;
          else if (!previous.pending || !equal(wrappers, previous.wrappers.before)) preserved.wrappers.push(token);
        }
      }
    }
  }
  const replaces = (token: string) => !!desired.replaceWrappers?.includes(wrapperFamily(token, appid));
  preserved.wrappers = preserved.wrappers.filter((token) => !replaces(token));
  const receipt: LaunchReceipt = { version: 1, env: [], wrappers: { before: withoutWrappers(parsed.wrappers, (token) => replaces(token) && !!desired.ownWrapper?.(token)), applied: [], added: [] } };
  parsed = { ...parsed, wrappers: withoutWrappers(parsed.wrappers, replaces) };
  for (const entry of restoreEnv) {
    const { name, before, applied } = entry;
    if (!validEnv(name, applied) || (before !== null && !validEnv(name, before))) return null;
    if (preserved.env.includes(name)) continue;
    const current = getEnv(parsed, name);
    if (current !== before && current !== applied) {
      preserved.env.push(name);
      continue;
    }
    parsed = assign(parsed, name, applied);
    receipt.env.push(entry);
  }
  const unowned = parsed;
  for (const [name, wanted] of Object.entries(desired.env ?? {})) {
    const replace = desired.replaceEnv?.includes(name);
    if (preserved.env.includes(name)) {
      if (!replace) continue;
      preserved.env = preserved.env.filter((kept) => kept !== name);
    }
    const found = getEnv(parsed, name);
    const before = found !== null && desired.ownEnv?.(name, found, (other) => getEnv(unowned, other)) ? null : found;
    const applied = joined(name, before, wanted);
    if (found === applied && before !== null && !replace) continue;
    if (before !== null && !replace) {
      preserved.env.push(name);
      continue;
    }
    parsed = assign(parsed, name, applied);
    receipt.env.push({ name, before, applied });
  }
  for (const token of desired.wrappers ?? []) {
    const existing = parsed.wrappers.find((candidate) => wrapperFamily(candidate, appid) === wrapperFamily(token, appid));
    if (existing) {
      if ((appid !== SKYRIM_STEAM_APP_ID || existing !== SKSE_WRAPPER) && !preserved.wrappers.includes(existing)) preserved.wrappers.push(existing);
      continue;
    }
    if (preserved.wrappers.some((existing) => wrapperFamily(existing, appid) === wrapperFamily(token, appid))) continue;
    parsed = addWrapper(parsed, token);
    receipt.wrappers.added.push(token);
  }
  receipt.wrappers.applied = [...parsed.wrappers];
  const value = serialize(parsed);
  return { value: value === serialize(parse(launch, appid)) ? launch : value, receipt, preserved, restoredMissing };
}
import { addWrapper, getEnv, parse, serialize, setEnv, SKYRIM_STEAM_APP_ID, SKSE_WRAPPER, type Parsed } from "../launch/compose";

