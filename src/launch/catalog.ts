// The launch-option pill catalog + the pill→token orchestration. Pure (no @decky)
// so it's unit-testable. The catalog is the single source of truth for which
// options we offer; compose.ts is the token engine underneath.
//
// Composition model: the user's ORIGINAL string is the baseline (it may carry
// EmuDeck/SRM content we don't own). To recompute we clone the baseline, strip
// every token WE own, then re-add the active selections — preserving anything
// unknown. Env/arg tokens are order-independent; wrappers keep their position.

import {
  Parsed,
  getEnv,
  setEnv,
  hasWrapper,
  addWrapper,
  removeWrapper,
  withoutMangoHud,
  hasArg,
  addArg,
  removeArg,
  serialize,
  envToken,
  parse,
} from "./compose";
import { GpuGen } from "./proton";
import { isCustomPillId } from "./customVars";

export type PillKind = "env" | "wrapper" | "arg";
export type Section = "common" | "advanced";
export type ToolKey = "lsfg" | "mangohud" | "gamemode" | "makoRun";

/** Detected host tools + distro — drives honest availability + the locale caveat. */
export interface LaunchTools {
  lsfg: boolean;
  mangohud: boolean;
  gamemode: boolean;
  makoRun: boolean;
  gamescope: boolean;
  distro: string; // "steamos" | "bazzite" | "cachyos" | "other"
  locale_reliable: boolean;
}

export interface PillOption {
  value: string;
  labelKey: string;
}

export interface Pill {
  id: string;
  section: Section;
  /** i18n key of the sub-group heading this pill sits under. */
  subgroup: string;
  kind: PillKind;
  labelKey: string;
  /** Raw user-visible label, used instead of labelKey for user-defined pills. */
  label?: string;
  /** Plain-language "what it does" line (required — the whole point of the row). */
  descKey: string;
  /** Raw description, used instead of descKey for user-defined pills. */
  desc?: string;
  /** Removed custom definition retained only so active game tokens remain removable. */
  retired?: boolean;
  /** Longer explanation + example, shown when the row is expanded. Derived as
   *  descKey with ".desc"→".help" when absent. */
  helpKey?: string;
  /** Safe, broadly-useful pick — gets a "Recomendado" badge + seeds "Empezar aquí". */
  recommended?: boolean;
  /** The real token/flag, shown small next to the title for those who know it. */
  raw?: string;
  /** Honest availability gate — the row shows disabled when the tool isn't detected. */
  requires?: ToolKey;
  /** Show only on these GPU generations (absent = any). FSR4 uses this to pick the
   *  right per-GPU env var: RDNA4 vs RDNA3 need different Proton flags. */
  gpus?: GpuGen[];
  capabilityEnv?: string;
  hiddenWhenSupported?: { env: string; gpus?: GpuGen[] }[];
  exclusiveGroup?: string;
  // env pills
  envName?: string;
  envValue?: string; // fixed value (simple env toggle)
  /** Free-text env (WINEDLLOVERRIDES): the user types the value; we own the whole var. */
  freeText?: boolean;
  placeholderKey?: string;
  // wrapper pills
  wrapper?: string;
  /** Env var that turns the same tool on without the wrapper (`MANGOHUD=1`): it reads
   *  as on, is kept instead of adding the wrapper, and is removed when switched off. */
  wrapperEnv?: { name: string; value: string };
  // arg pills (single flag)
  arg?: string;
  // value pills (env → sets envName; arg → adds one of the flags)
  options?: PillOption[];
}

// A pill's on/off (or chosen/typed value). true/undefined for toggles; the chosen
// value string for value/free-text pills (raw, so anything outside our set is kept).
export type Selections = Record<string, string | boolean>;

// A single-choice pill whose baseline had TWO+ of its flags (e.g. `-dx11 -dx12`):
// neither on nor off, so the rebuild preserves all its flags until the user picks
// one. Distinct from "off" (undefined), which removes the flag.
export const AMBIGUOUS = "__PDC_AMBIGUOUS__";

// Usage counts per pill id (how often the user applies each) → the "Frecuentes"
// shortcut row surfaces the ones they actually use.
export type Usage = Record<string, number>;

// Wrappers are listed outer→inner: gamemoderun wraps mangohud wraps ~/lsfg wraps
// ~/.local/bin/mako-run wraps the game. Added in this array order, so a newly-enabled
// wrapper lands in the right place while any pre-existing (unknown) wrapper stays outermost.
export const CATALOG: Pill[] = [
  // ── Común ────────────────────────────────────────────────────────────────
  { id: "mangohud", section: "common", subgroup: "params.sub.perf", kind: "wrapper", wrapper: "mangohud", wrapperEnv: { name: "MANGOHUD", value: "1" }, raw: "mangohud", requires: "mangohud", labelKey: "params.pill.mangohud", descKey: "params.pill.mangohud.desc" },
  { id: "gamemode", section: "common", subgroup: "params.sub.perf", kind: "wrapper", wrapper: "gamemoderun", raw: "gamemoderun", requires: "gamemode", labelKey: "params.pill.gamemode", descKey: "params.pill.gamemode.desc" },
  { id: "lsfg", section: "common", subgroup: "params.sub.perf", kind: "wrapper", wrapper: "~/lsfg", raw: "~/lsfg", requires: "lsfg", labelKey: "params.pill.lsfg", descKey: "params.pill.lsfg.desc" },
  { id: "makoRun", section: "common", subgroup: "params.sub.perf", kind: "wrapper", wrapper: "~/.local/bin/mako-run", raw: "~/.local/bin/mako-run", requires: "makoRun", labelKey: "params.pill.makoRun", descKey: "params.pill.makoRun.desc" },
  { id: "langEs", section: "common", subgroup: "params.sub.lang", kind: "env", envName: "LANG", envValue: "es_ES.UTF-8", raw: "LANG", labelKey: "params.pill.langEs", descKey: "params.pill.langEs.desc" },
  { id: "noVideo", section: "common", recommended: true, subgroup: "params.sub.startup", kind: "arg", arg: "-novid", raw: "-novid", labelKey: "params.pill.novid", descKey: "params.pill.novid.desc" },

  // ── Avanzado · Proton (compatibilidad) ────────────────────────────────────
  { id: "protonLaa", section: "advanced", recommended: true, subgroup: "params.sub.proton", kind: "env", envName: "PROTON_FORCE_LARGE_ADDRESS_AWARE", envValue: "1", raw: "PROTON_FORCE_LARGE_ADDRESS_AWARE", labelKey: "params.pill.protonLaa", descKey: "params.pill.protonLaa.desc" },
  { id: "protonNoFsync", section: "advanced", subgroup: "params.sub.proton", kind: "env", envName: "PROTON_NO_FSYNC", envValue: "1", raw: "PROTON_NO_FSYNC", labelKey: "params.pill.protonNoFsync", descKey: "params.pill.protonNoFsync.desc" },
  { id: "protonNoNtsync", section: "advanced", subgroup: "params.sub.proton", kind: "env", envName: "PROTON_NO_NTSYNC", envValue: "1", raw: "PROTON_NO_NTSYNC", labelKey: "params.pill.protonNoNtsync", descKey: "params.pill.protonNoNtsync.desc" },
  { id: "protonWined3d", section: "advanced", subgroup: "params.sub.proton", kind: "env", envName: "PROTON_USE_WINED3D", envValue: "1", raw: "PROTON_USE_WINED3D", labelKey: "params.pill.protonWined3d", descKey: "params.pill.protonWined3d.desc" },
  { id: "protonLog", section: "advanced", subgroup: "params.sub.proton", kind: "env", envName: "PROTON_LOG", envValue: "1", raw: "PROTON_LOG", labelKey: "params.pill.protonLog", descKey: "params.pill.protonLog.desc" },
  { id: "heapDelayFree", section: "advanced", subgroup: "params.sub.proton", kind: "env", envName: "PROTON_HEAP_DELAY_FREE", envValue: "1", raw: "PROTON_HEAP_DELAY_FREE", labelKey: "params.pill.heapDelayFree", descKey: "params.pill.heapDelayFree.desc" },

  // ── Avanzado · Escalado (según versión + GPU) ─────────────────────────────
  // Custom Proton builds keep their per-GPU variables. Official Proton uses the
  // shorter FSR4_UPGRADE name; it is the fallback when no custom variant applies
  // to this GPU, so builds exposing both never show duplicate switches.
  {
    id: "fsr4", section: "advanced", subgroup: "params.sub.upscaling", kind: "env",
    envName: "PROTON_FSR4_UPGRADE", envValue: "1", raw: "PROTON_FSR4_UPGRADE",
    exclusiveGroup: "fsr4-upgrade", gpus: ["rdna4"],
    labelKey: "params.pill.fsr4", descKey: "params.pill.fsr4.desc",
  },
  {
    id: "fsr4Rdna3", section: "advanced", subgroup: "params.sub.upscaling", kind: "env",
    envName: "PROTON_FSR4_RDNA3_UPGRADE", envValue: "1", raw: "PROTON_FSR4_RDNA3_UPGRADE",
    exclusiveGroup: "fsr4-upgrade", gpus: ["rdna3"],
    labelKey: "params.pill.fsr4", descKey: "params.pill.fsr4.desc",
  },
  {
    id: "fsr4Official", section: "advanced", subgroup: "params.sub.upscaling", kind: "env",
    envName: "FSR4_UPGRADE", envValue: "1", raw: "FSR4_UPGRADE",
    capabilityEnv: "FSR4_UPGRADE",
    hiddenWhenSupported: [
      { env: "PROTON_FSR4_UPGRADE", gpus: ["rdna4"] },
      { env: "PROTON_FSR4_RDNA3_UPGRADE", gpus: ["rdna3"] },
    ],
    // No GPU list: on a GPU Panel can't place it stays available, never hidden.
    exclusiveGroup: "fsr4-upgrade",
    labelKey: "params.pill.fsr4", descKey: "params.pill.fsr4.desc",
  },
  { id: "optiscaler", section: "advanced", subgroup: "params.sub.upscaling", kind: "env", envName: "PROTON_USE_OPTISCALER", envValue: "1", raw: "PROTON_USE_OPTISCALER", labelKey: "params.pill.optiscaler", descKey: "params.pill.optiscaler.desc" },

  // ── Avanzado · Pantalla ───────────────────────────────────────────────────
  { id: "protonHdr", section: "advanced", subgroup: "params.sub.display", kind: "env", envName: "PROTON_ENABLE_HDR", envValue: "1", raw: "PROTON_ENABLE_HDR", labelKey: "params.pill.protonHdr", descKey: "params.pill.protonHdr.desc" },
  { id: "protonWayland", section: "advanced", subgroup: "params.sub.display", kind: "env", envName: "PROTON_ENABLE_WAYLAND", envValue: "1", raw: "PROTON_ENABLE_WAYLAND", labelKey: "params.pill.protonWayland", descKey: "params.pill.protonWayland.desc" },

  // ── Avanzado · Renderizado ────────────────────────────────────────────────
  { id: "noDxr", section: "advanced", recommended: true, subgroup: "params.sub.render", kind: "env", envName: "VKD3D_CONFIG", envValue: "nodxr", raw: "VKD3D_CONFIG", labelKey: "params.pill.noDxr", descKey: "params.pill.noDxr.desc" },
  { id: "dxvkD3d8", section: "advanced", subgroup: "params.sub.render", kind: "env", envName: "PROTON_DXVK_D3D8", envValue: "1", raw: "PROTON_DXVK_D3D8", labelKey: "params.pill.dxvkD3d8", descKey: "params.pill.dxvkD3d8.desc" },
  {
    id: "renderer", section: "advanced", subgroup: "params.sub.render", kind: "arg",
    labelKey: "params.pill.renderer", descKey: "params.pill.renderer.desc",
    options: [
      { value: "-vulkan", labelKey: "params.renderer.vulkan" },
      { value: "-dx11", labelKey: "params.renderer.dx11" },
      { value: "-dx12", labelKey: "params.renderer.dx12" },
    ],
  },
  {
    id: "windowMode", section: "advanced", subgroup: "params.sub.render", kind: "arg",
    labelKey: "params.pill.windowMode", descKey: "params.pill.windowMode.desc",
    options: [
      { value: "-windowed", labelKey: "params.window.windowed" },
      { value: "-fullscreen", labelKey: "params.window.fullscreen" },
    ],
  },

  // ── Avanzado · Librerías (DLL) ────────────────────────────────────────────
  { id: "winedll", section: "advanced", subgroup: "params.sub.dlls", kind: "env", envName: "WINEDLLOVERRIDES", freeText: true, raw: "WINEDLLOVERRIDES", placeholderKey: "params.pill.winedll.placeholder", labelKey: "params.pill.winedll", descKey: "params.pill.winedll.desc" },

  // ── Avanzado · Opciones del juego ─────────────────────────────────────────
  { id: "noJoy", section: "advanced", subgroup: "params.sub.gameArgs", kind: "arg", arg: "-nojoy", raw: "-nojoy", labelKey: "params.pill.nojoy", descKey: "params.pill.nojoy.desc" },
  { id: "highPriority", section: "advanced", subgroup: "params.sub.gameArgs", kind: "arg", arg: "-high", raw: "-high", labelKey: "params.pill.high", descKey: "params.pill.high.desc" },
  { id: "preferSdl", section: "advanced", subgroup: "params.sub.gameArgs", kind: "env", envName: "PROTON_PREFER_SDL", envValue: "1", raw: "PROTON_PREFER_SDL", labelKey: "params.pill.preferSdl", descKey: "params.pill.preferSdl.desc" },
];

/** Sub-group order within each section (kept stable; pills render grouped by these). */
export const SUBGROUP_ORDER: Record<Section, string[]> = {
  common: ["params.sub.perf", "params.sub.lang", "params.sub.startup"],
  advanced: ["params.sub.proton", "params.sub.upscaling", "params.sub.display", "params.sub.render", "params.sub.dlls", "params.sub.gameArgs", "params.sub.custom"],
};

/** Every token the base catalog owns (env names, arg flags, option values) — the
 *  set a user-defined variable must not collide with. */
export function baseCatalogTokens(catalog: Pill[] = CATALOG): Set<string> {
  const s = new Set<string>();
  for (const p of catalog) {
    if (p.envName) s.add(p.envName);
    if (p.arg) s.add(p.arg);
    for (const o of p.options ?? []) s.add(o.value);
  }
  return s;
}

function requiredCapability(pill: Pill): string | undefined {
  return pill.capabilityEnv
    ?? (pill.envName?.startsWith("PROTON_") ? pill.envName : undefined);
}

function capabilitySupported(pill: Pill, supportedEnvs: string[]): boolean {
  const required = requiredCapability(pill);
  return !required || supportedEnvs.includes(required);
}

/** Whether a pill applies here. A Proton capability env shows only if the game's
 *  build actually supports that variable (`supportedEnvs`, read from its script)
 *  — self-updating per version, never faking unsupported options. GPU-gated pills
 *  (FSR4) also need a matching GPU. Other envs such as LANG always show.
 *  Tool availability is separate (those show disabled, not hidden). */
export function pillVisible(pill: Pill, supportedEnvs: string[], gpu: GpuGen): boolean {
  // User-defined pills aren't capability-gated (we can't verify an arbitrary var).
  if (isCustomPillId(pill.id)) return true;
  if (pill.gpus && !pill.gpus.includes(gpu)) return false;
  if (pill.hiddenWhenSupported?.some(({ env, gpus }) =>
    supportedEnvs.includes(env) && (!gpus || gpus.includes(gpu)))) return false;
  return capabilitySupported(pill, supportedEnvs);
}

export function updateSelection(
  current: Selections,
  id: string,
  value: string | boolean | null,
  catalog: Pill[] = CATALOG,
): Selections {
  const next = { ...current };
  const group = catalog.find((pill) => pill.id === id)?.exclusiveGroup;
  if (group) {
    for (const pill of catalog) {
      if (pill.exclusiveGroup === group) delete next[pill.id];
    }
  }
  delete next[id];
  if (value !== null && value !== false) next[id] = value;
  return next;
}

// Wrapper chain order (outer→inner), independent of display order: gamemode wraps
// mangohud wraps lsfg wraps the game. Newly-enabled wrappers are added in this order.
const WRAPPER_PRECEDENCE: Record<string, number> = { gamemoderun: 0, mangohud: 1, "~/lsfg": 2, "~/.local/bin/mako-run": 3 };

export function isActive(sel: string | boolean | undefined): boolean {
  return sel !== undefined && sel !== false && sel !== AMBIGUOUS;
}

export function selectionForPill(
  pill: Pill,
  selections: Selections,
  gpu: GpuGen,
  supportedEnvs: string[],
  catalog: Pill[] = CATALOG,
): string | boolean | undefined {
  const direct = selections[pill.id];
  if (isActive(direct) || !pill.exclusiveGroup) return direct;
  const equivalent = catalog.find((candidate) =>
    candidate.exclusiveGroup === pill.exclusiveGroup
    && (!candidate.gpus || candidate.gpus.includes(gpu))
    && capabilitySupported(candidate, supportedEnvs)
    && isActive(selections[candidate.id]));
  return equivalent ? selections[equivalent.id] : direct;
}

/** True when the pill owns its whole env variable (value pills + free-text), vs a
 *  fixed-value env we only own when the value matches ours. */
function ownsVar(pill: Pill): boolean {
  return !!pill.options || !!pill.freeText;
}

/** The value an env pill expects for its "on" state (fixed value, or "1"). */
function fixedEnvValue(pill: Pill): string {
  return pill.envValue ?? "1";
}

/** Whether a pill is usable on this host (tool present, or no tool needed). */
export function isPillAvailable(pill: Pill, tools: LaunchTools | null): boolean {
  if (!pill.requires) return true;
  return !!tools && !!tools[pill.requires];
}

function hasWrapperEnv(p: Parsed, pill: Pill): boolean {
  return !!pill.wrapperEnv && getEnv(p, pill.wrapperEnv.name) === pill.wrapperEnv.value;
}

/** Remove the env/arg tokens a pill owns. A fixed-value env (LANG, PROTON_LOG=1)
 *  is only stripped when its current value is OURS — so a user's own `LANG=fr_FR`
 *  is never clobbered. A value/free-text pill owns the whole variable. Wrappers
 *  are handled position-preserving in buildLaunchOptions. */
function stripPill(p: Parsed, pill: Pill): Parsed {
  if (pill.kind === "env" && pill.envName) {
    if (ownsVar(pill)) p = setEnv(p, pill.envName, null);
    else if (getEnv(p, pill.envName) === fixedEnvValue(pill)) p = setEnv(p, pill.envName, null);
  } else if (pill.kind === "arg") {
    if (pill.arg) p = removeArg(p, pill.arg);
    for (const o of pill.options ?? []) p = removeArg(p, o.value);
  }
  return p;
}

/** What was typed in a free-text pill, without the quotes around it. */
export const freeTextValue = (written: string): string => written.replace(/^(["'])(.*)\1$/s, "$2");

/** A list of libraries as Wine reads it: `dxgi=n,b;d3d12=n`, or one that adds to a variable. */
const DLL_LIST = /^(?:[\w.*+=,;\s-]|\$\w+|\$\{\w+\})*$/;

/** As the shell needs it: in quotes when it carries spaces or `;`. */
function freeTextToken(written: string): string {
  return /[\s;]/.test(written) && !/["'\\]/.test(written) ? `"${written.trim()}"` : written;
}

/** What an env pill writes after its `=`. */
const envValue = (pill: Pill, sel: string | boolean): string =>
  pill.freeText ? freeTextToken(String(sel)) : ownsVar(pill) ? String(sel) : fixedEnvValue(pill);

/** Add an env/arg pill's tokens for the given selection value. */
function addPill(p: Parsed, pill: Pill, sel: string | boolean): Parsed {
  if (pill.kind === "env" && pill.envName) {
    p = setEnv(p, pill.envName, envValue(pill, sel));
  } else if (pill.kind === "arg") {
    const flag = pill.options ? String(sel) : pill.arg;
    if (flag) p = addArg(p, flag);
  }
  return p;
}

/**
 * Read which pills are active in the baseline (drives the editor's initial
 * state). Value/free-text pills return their raw current value (so anything
 * outside our set is preserved). A fixed-value env is active only when its value
 * matches ours (a user's `LANG=fr_FR` reads as off, not our Spanish pill).
 */
export function detectSelections(baseline: Parsed, catalog: Pill[] = CATALOG): Selections {
  const out: Selections = {};
  for (const pill of catalog) {
    if (pill.kind === "env" && pill.envName) {
      const v = getEnv(baseline, pill.envName);
      if (ownsVar(pill)) {
        if (v !== null) out[pill.id] = v;
      } else if (v === fixedEnvValue(pill)) {
        out[pill.id] = true;
      }
    } else if (pill.kind === "wrapper" && pill.wrapper) {
      if (hasWrapper(baseline, pill.wrapper) || hasWrapperEnv(baseline, pill)) out[pill.id] = true;
    } else if (pill.kind === "arg") {
      if (pill.options) {
        // Only claim the pill when exactly one of its flags is present. Two present
        // (e.g. `-dx11 -dx12`) is an ambiguous user state → leave it unset so a
        // rebuild preserves both instead of dropping one.
        const present = pill.options.filter((o) => hasArg(baseline, o.value));
        if (present.length === 1) out[pill.id] = present[0].value;
        else if (present.length > 1) out[pill.id] = AMBIGUOUS;
      } else if (pill.arg && hasArg(baseline, pill.arg)) {
        out[pill.id] = true;
      }
    }
  }
  return out;
}

/** The exact token strings our ACTIVE selections contribute — lets the preview
 *  color our additions vs the user's pre-existing (preserved) content. */
export function ownedTokens(selections: Selections, catalog: Pill[] = CATALOG): Set<string> {
  const out = new Set<string>();
  for (const pill of catalog) {
    const sel = selections[pill.id];
    if (!isActive(sel)) continue;
    if (pill.kind === "env" && pill.envName) {
      out.add(envToken(pill.envName, envValue(pill, sel)));
    } else if (pill.kind === "wrapper" && pill.wrapper) {
      out.add(pill.wrapper);
      if (pill.wrapperEnv) out.add(envToken(pill.wrapperEnv.name, pill.wrapperEnv.value));
    } else if (pill.kind === "arg") {
      const flag = pill.options ? String(sel) : pill.arg;
      if (flag) out.add(flag);
    }
  }
  return out;
}

/**
 * Compose the final launch-options string. Env/arg tokens are strip-then-add
 * (order-independent). Wrappers are POSITION-PRESERVING: an active wrapper that's
 * already present is left where it is (so a hand-written `mangohud --dlsym` keeps
 * its argument adjacent), a deselected one is removed, and a newly-enabled one is
 * appended in canonical order. Unknown/pre-existing content is preserved. A
 * malformed baseline is returned untouched. An active free-text pill with an
 * empty value contributes nothing (we don't write `WINEDLLOVERRIDES=`).
 */
export function buildLaunchOptions(
  baseline: Parsed,
  selections: Selections,
  catalog: Pill[] = CATALOG,
): string {
  if (baseline.malformed) return serialize(baseline);
  if (!baseline.envAfter && !selections.mangohud && (hasWrapper(baseline, "mangohud") || getEnv(baseline, "MANGOHUD") === "1")) {
    const original = detectSelections(baseline, catalog);
    if (original.mangohud && catalog.every(({ id }) => id === "mangohud" || selections[id] === original[id])) {
      return withoutMangoHud(baseline);
    }
  }
  let p = baseline;
  for (const pill of catalog) {
    const active = isActive(selections[pill.id]);
    if (pill.kind === "wrapper" && pill.wrapper) {
      if (!active) {
        p = removeWrapper(p, pill.wrapper);
        if (hasWrapperEnv(p, pill)) p = setEnv(p, pill.wrapperEnv!.name, null);
      }
    } else if (pill.options) {
      // Strip a single-choice pill's flags when switching (a value) OR turning it off
      // (undefined) — but NOT when ambiguous (two+ present), where we preserve them
      // until the user resolves it. `active` is false for both off and ambiguous, so
      // key off the AMBIGUOUS marker directly.
      if (selections[pill.id] !== AMBIGUOUS) p = stripPill(p, pill);
    } else {
      p = stripPill(p, pill);
    }
  }
  // Wrappers first, in chain-precedence order (a newly-enabled one lands right).
  const activeWrappers = catalog
    .filter((pill) => pill.kind === "wrapper" && pill.wrapper && isActive(selections[pill.id]))
    .sort((a, b) => (WRAPPER_PRECEDENCE[a.wrapper!] ?? 99) - (WRAPPER_PRECEDENCE[b.wrapper!] ?? 99));
  for (const pill of activeWrappers) if (!hasWrapperEnv(p, pill)) p = addWrapper(p, pill.wrapper!);
  // Then env/arg tokens.
  for (const pill of catalog) {
    const sel = selections[pill.id];
    if (!isActive(sel) || (pill.kind === "wrapper" && pill.wrapper)) continue;
    if (pill.freeText && String(sel).trim() === "") continue; // empty free-text = off
    p = addPill(p, pill, sel);
  }
  return serialize(p);
}

/** The selections to write, and the ones left out because the options could not be read back with them, or carry more
 *  than their own value: what Steam has for those stays meanwhile. */
export function splitSelections(baseline: Parsed, selections: Selections, catalog: Pill[] = CATALOG, appid?: string): { valid: Selections; rejected: Selections } {
  const original = detectSelections(baseline, catalog);
  const added = catalog.filter(({ id }) => isActive(selections[id]) && selections[id] !== original[id]);
  let valid = { ...selections };
  for (const { id } of added) {
    if (original[id] === undefined) delete valid[id];
    else valid[id] = original[id];
  }
  const rejected: Selections = {};
  for (const { id, freeText } of added) {
    const next = { ...valid, [id]: selections[id] };
    if ((!freeText || DLL_LIST.test(freeTextValue(String(selections[id]))))
      && !parse(buildLaunchOptions(baseline, next, catalog), appid).malformed) valid = next;
    else rejected[id] = selections[id];
  }
  return { valid, rejected };
}

/** The row's long-help i18n key (explicit helpKey, else descKey with .desc→.help). */
export function helpKeyOf(pill: Pill): string {
  return pill.helpKey ?? pill.descKey.replace(/\.desc$/, ".help");
}

/** Resolved row label/description: raw text for user-defined pills, else the i18n key. */
export function pillLabel(pill: Pill, t: (k: string) => string): string {
  return pill.label ?? t(pill.labelKey);
}
export function pillDesc(pill: Pill, t: (k: string) => string): string {
  return pill.desc ?? t(pill.descKey);
}
/** Expanded-help text: raw desc for user-defined pills (no i18n key), else the help key. */
export function pillHelp(pill: Pill, t: (k: string) => string): string {
  return isCustomPillId(pill.id) ? pill.desc ?? "" : t(helpKeyOf(pill));
}

/** Safe recommended picks that apply here — seeds "Empezar aquí" when there's no usage. */
export function recommendedPills(
  tools: LaunchTools | null,
  supportedEnvs: string[],
  gpu: GpuGen,
  n = 4,
  catalog: Pill[] = CATALOG,
): Pill[] {
  return catalog
    .filter((p) => p.recommended && isPillAvailable(p, tools) && pillVisible(p, supportedEnvs, gpu))
    .slice(0, n);
}

/** The user's most-used AVAILABLE pills (count > 0), most-first, capped at `n` —
 *  the "Frecuentes" shortcut row. Ties broken by catalog order for stability. */
export function frequentPills(
  usage: Usage,
  tools: LaunchTools | null,
  n = 4,
  catalog: Pill[] = CATALOG,
): Pill[] {
  return catalog
    .filter((p) => isPillAvailable(p, tools) && (usage[p.id] ?? 0) > 0)
    .sort((a, b) => (usage[b.id] ?? 0) - (usage[a.id] ?? 0))
    .slice(0, n);
}
