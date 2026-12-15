export interface LaunchReceipt {
  version: 1;
  pending?: boolean;
  env: { name: string; before: string | null; applied: string }[];
  wrappers: { before: string[]; applied: string[]; added: string[] };
}

export interface LaunchOverlay {
  env?: Record<string, string>;
  wrappers?: string[];
  replaceEnv?: string[];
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

export function requiresLauncher(appid: string | undefined, env: Record<string, string> = {}, wrappers: string[] = [], receipt?: LaunchReceipt | null): boolean {
  const uses = (name: string) => !!env[name] || !!receipt?.env.some(entry => entry.name === name);
  if (appid === "4162040") return uses("PDC_ZZZ_EXE");
  return appid === SKYRIM_STEAM_APP_ID && (uses("PDC_LAUNCH_EXE") || wrappers.includes(SKSE_WRAPPER)
    || !!receipt?.wrappers.added.includes(SKSE_WRAPPER));
}

function wrapperFamily(token: string, appid?: string): string {
  if (appid === SKYRIM_STEAM_APP_ID && token === SKSE_WRAPPER) return token;
  const parts = token.replace(/^(["'])(.*)\1$/, "$2").split("/");
  const name = parts[parts.length - 1];
  return ["mako-run", "mako-launch", "mako-framegen"].includes(name) ? "mako" : name;
}

function assign(parsed: Parsed, name: string, value: string | null): Parsed {
  if (value === null || getEnv(parsed, name) === null) return setEnv(parsed, name, value);
  return { ...parsed, envs: parsed.envs.map((e) => e.name === name ? { name, value } : e) };
}

function validEnv(name: string, value: string): boolean {
  if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(name)) return false;
  const parsed = parse(`${name}=${value} %command%`);
  return !parsed.malformed && parsed.envs.length === 1 && parsed.envs[0].value === value && !parsed.wrappers.length && !parsed.suffix.length;
}

function validWrapper(token: string, appid?: string): boolean {
  const parsed = parse(`${token} %command%`, appid);
  return !parsed.malformed && !parsed.envs.length && equal(parsed.wrappers, [token]) && !parsed.suffix.length;
}

export type GeUpgrade = "PROTON_FSR4_UPGRADE" | "PROTON_MLFG_UPGRADE";

export const GE_OVERLAP_KEYS: GeUpgrade[] = ["PROTON_FSR4_UPGRADE", "PROTON_MLFG_UPGRADE"];

export function readableGeLaunch(launch: string, requested: GeUpgrade[], appid?: string): boolean {
  const parsed = parse(launch, appid);
  return !parsed.malformed && requested.every((key) => parsed.envs.filter((entry) => entry.name === key).length <= 1
    && !parsed.wrappers.some((token) => token.includes(`${key}=`)));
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
  const parsed = parse(launch, appid);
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
  if (parsed.malformed || new Set(parsed.envs.map((e) => e.name)).size !== parsed.envs.length) return null;
  // Executable replacement needs its environment before %command%. Unifideck places it after the game ID.
  if (parsed.envAfter && requiresLauncher(appid, desired.env ?? {}, desired.wrappers)) return null;
  if (Object.entries(desired.env ?? {}).some(([name, value]) => !validEnv(name, value)) || (desired.wrappers ?? []).some((token) => !validWrapper(token, appid))) return null;
  const preserved: LaunchOverlayPlan["preserved"] = { env: [], wrappers: [] };
  let restoredMissing = 0;
  if (previous) {
    if (previous.version !== 1 || previous.env.some((e) => !validEnv(e.name, e.applied) || (e.before !== null && !validEnv(e.name, e.before)))) return null;
    for (const entry of previous.env) {
      const current = getEnv(parsed, entry.name);
      if (current === entry.applied) parsed = assign(parsed, entry.name, entry.before);
      else if (restoreMissing && current === null && entry.before === null && desired.env?.[entry.name] !== undefined) restoredMissing++;
      else if (!previous.pending || current !== entry.before) preserved.env.push(entry.name);
    }
    if (previous.wrappers.added.length) {
      if (equal(parsed.wrappers, previous.wrappers.applied)) parsed = { ...parsed, wrappers: [...previous.wrappers.before] };
      else {
        const { wrappers, customized, missing } = withoutOwnedWrappers(parsed.wrappers, previous.wrappers.added);
        parsed = { ...parsed, wrappers };
        preserved.wrappers.push(...customized);
        for (const token of missing) {
          if (restoreMissing && desired.wrappers?.some((target) => wrapperFamily(target, appid) === wrapperFamily(token, appid))) restoredMissing++;
          else if (!previous.pending || !equal(wrappers, previous.wrappers.before)) preserved.wrappers.push(token);
        }
      }
    }
  }
  const receipt: LaunchReceipt = { version: 1, env: [], wrappers: { before: [...parsed.wrappers], applied: [], added: [] } };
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
  for (const [name, applied] of Object.entries(desired.env ?? {})) {
    if (preserved.env.includes(name)) continue;
    const before = getEnv(parsed, name);
    if (before === applied) continue;
    if (before !== null && !desired.replaceEnv?.includes(name)) {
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

