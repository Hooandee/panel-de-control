// Launch-options token engine. Pure (no @decky imports) so it's unit-testable.
//
// Steam's launch-options field is modeled as three zones around the %command%
// token, which stands for the game's real executable + its own args:
//
//     [ env vars ][ wrappers ]  %command%  [ suffix args ]
//
// - env vars (NAME=value) and wrappers (mangohud, gamemoderun, ~/lsfg, …) run
//   BEFORE the token, left→right (each wraps the next).
// - args after the token are appended to the game's own command line.
// - no %command% → the whole string is args (suffix); to add any env/wrapper we
//   must introduce the token (see serialize).
//
// This engine only splits/joins and adds/removes tokens by identity. It knows
// nothing about specific pills — the catalog maps pills onto these primitives, so
// anything we don't own (e.g. an EmuDeck/SRM string) is preserved verbatim.

export interface EnvVar {
  name: string;
  value: string;
}

export interface Parsed {
  envs: EnvVar[];
  wrappers: string[];
  suffix: string[];
  /** Whether the source string contained a %command% token. */
  hasCommand: boolean;
  /** More than one %command% (or otherwise ambiguous) → do not mutate. */
  malformed: boolean;
  /** The original source string, verbatim — returned as-is when malformed. */
  raw: string;
  /** Unifideck's `store:game_id` token: its launcher only honours variables written after it. */
  envAfter?: string;
}

const COMMAND = "%command%";
export const SKYRIM_STEAM_APP_ID = "489830";
export const SKSE_WRAPPER = 'bash -c \'exec "${@/SkyrimSELauncher.exe/skse64_loader.exe}"\' --';
const ENV_RE = /^[A-Za-z_][A-Za-z0-9_]*=/;
const ENV_COMMAND = /^(?:\/(?:usr\/)?bin\/)?env$/;
// From Unifideck's launch options guide: `<id> VAR=value` works, `VAR=value %command% <id>` can lose the variable,
// and a bare `%command% <id>` does not launch.
const UNIFIDECK_ID_RE = /^(?:epic|gog|amazon|ubisoft|battlenet|microsoft|gamevault|itch):[A-Za-z0-9][A-Za-z0-9._-]*$/;

/** Split on whitespace but keep quoted substrings and backslash-escaped characters
 *  (including escaped whitespace, e.g. `hello\ world`) intact, so a value never
 *  gets split mid-token and re-joined into a corrupt command. */
function tokenize(s: string): { tokens: string[]; unbalanced: boolean } {
  const tokens: string[] = [];
  let cur = "";
  let quote: string | null = null;
  let escaped = false;
  for (const ch of s.trim()) {
    if (escaped) {
      cur += ch;
      escaped = false;
    } else if (ch === "\\") {
      cur += ch;
      escaped = true;
    } else if (quote) {
      cur += ch;
      if (ch === quote) quote = null;
    } else if (ch === '"' || ch === "'") {
      cur += ch;
      quote = ch;
    } else if (/\s/.test(ch)) {
      if (cur) {
        tokens.push(cur);
        cur = "";
      }
    } else {
      cur += ch;
    }
  }
  if (cur) tokens.push(cur);
  // A dangling quote or trailing backslash means we can't reason about the string.
  return { tokens, unbalanced: quote !== null || escaped };
}

// Shell operators / expansions our simple model can't safely rewrite around.
const SHELL_OPS_RE = /[;&|`<>$]|\$\(/;

/** A token whose symbols are all quoted or escaped as sh reads them, such as "Ratchet & Clank.iso". */
const LITERAL_TOKEN_RE = /^(?:'[^']*'|"(?:[^"`$\\]|\\.)*"|\\.|[^'"\\;&|`<>$])*$/;

/** `$HOME` or `${XDG_DATA_HOME}`: the shell expands it wherever the token ends up. */
const VARIABLE_RE = /\$(?:[A-Za-z_]\w*|\{[A-Za-z_]\w*\})/g;

function hasShellOperators(tokens: string[], argsFrom: number): boolean {
  return tokens.some((written, index) => {
    const token = index < argsFrom ? written.replace(VARIABLE_RE, "") : written;
    if (index >= argsFrom) return SHELL_OPS_RE.test(token) && !LITERAL_TOKEN_RE.test(token);
    const wine = /^WINEDLLOVERRIDES=(["'])[a-zA-Z0-9_.*=,;\s-]*\1$/.test(token);
    return SHELL_OPS_RE.test(wine ? token.replace(/;/g, "") : token);
  });
}

function toEnv(token: string): EnvVar {
  const eq = token.indexOf("=");
  return { name: token.slice(0, eq), value: token.slice(eq + 1) };
}

/** The one authority for serializing an env assignment (so the preview's token
 *  matching in catalog.ownedTokens can't drift from what serialize() emits). */
export function envToken(name: string, value: string): string {
  return `${name}=${value}`;
}

/** Why parse() refuses a string, in words that carry none of its text. */
export function unreadableCause(launch: string, appid?: string): string {
  const { tokens, unbalanced } = tokenize(launch);
  const commands = (launch.match(/%command%/g) || []).length;
  if (unbalanced) return "open_quote";
  if (/[\r\n]/.test(launch)) return "line_break";
  if (commands > 1) return "several_commands";
  if (commands !== tokens.filter((token) => token === COMMAND).length) return "embedded_command";
  const parsed = parse(launch, appid);
  if (parsed.malformed) {
    const command = tokens.indexOf(COMMAND);
    return hasShellOperators(tokens.slice(command + 1), 0) ? "symbol_in_arguments" : "symbol_before_command";
  }
  const names = parsed.envs.map((entry) => entry.name);
  return new Set(names).size !== names.length ? "repeated_variable" : "other";
}

/** The launch options with these exact words changed, for a string parse() refuses; null when one of them isn't there once. */
export function replaceWords(launch: string, words: [word: string, next: string][]): string | null {
  let rest = launch;
  for (const [word, next] of words) {
    const parts = rest.split(new RegExp(`(?<=^|\\s)${word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?:\\s+|$)`));
    if (parts.length !== 2) return null;
    rest = parts.join(next && parts[1] ? `${next} ` : next);
  }
  return rest;
}

export function parse(str: string, appid?: string): Parsed {
  const raw = str ?? "";
  const { tokens, unbalanced } = tokenize(raw);
  const cmdCount = tokens.filter((t) => t === COMMAND).length;
  const idx = tokens.indexOf(COMMAND);
  const skse = appid === SKYRIM_STEAM_APP_ID && idx >= 4
    && tokens.slice(idx - 4, idx).join(" ") === SKSE_WRAPPER
    && raw.slice(0, raw.indexOf(COMMAND)).trimEnd().endsWith(SKSE_WRAPPER);
  const prefixEnd = skse ? idx - 4 : idx;
  const checkedTokens = skse ? [...tokens.slice(0, prefixEnd), ...tokens.slice(idx)] : tokens;
  const rawCmdCount = (raw.match(/%command%/g) || []).length;
  const empty: Parsed = { envs: [], wrappers: [], suffix: [], hasCommand: false, malformed: false, raw };
  // Read-only (never mutate) when the string is beyond our simple 3-zone model:
  // dangling quote/escape, shell operators, more than one %command%, or a %command%
  // that isn't a standalone token (e.g. embedded in a quoted `sh -c "…%command%"`).
  if (unbalanced || /[\r\n]/.test(raw) || hasShellOperators(checkedTokens, checkedTokens.indexOf(COMMAND) + 1) || cmdCount > 1 || rawCmdCount !== cmdCount) {
    return { ...empty, malformed: true };
  }

  const prefix = idx < 0 ? [] : tokens.slice(0, prefixEnd);
  let suffix = tokens.slice(idx + 1);
  const envs: EnvVar[] = [];
  const wrappers: string[] = [];
  for (const tok of prefix) {
    if (ENV_RE.test(tok)) envs.push(toEnv(tok));
    else wrappers.push(tok);
  }
  if (skse) {
    wrappers.push(SKSE_WRAPPER);
    return { envs, wrappers, suffix, hasCommand: true, malformed: false, raw };
  }
  const id = suffix.findIndex((tok) => UNIFIDECK_ID_RE.test(tok));
  if (id < 0) return { envs, wrappers, suffix, hasCommand: idx >= 0, malformed: false, raw };
  const after = suffix.slice(id + 1);
  for (const tok of after) if (ENV_RE.test(tok)) envs.push(toEnv(tok));
  suffix = [...suffix.slice(0, id + 1), ...after.filter((tok) => !ENV_RE.test(tok))];
  return { envs, wrappers, suffix, hasCommand: idx >= 0, malformed: false, raw, envAfter: suffix[id] };
}

export function serialize(p: Parsed): string {
  // A malformed string is never mutated — hand back exactly what we read.
  if (p.malformed) return p.raw;
  // Fully empty → clean empty string (never leave a bare "%command%").
  if (p.envs.length === 0 && p.wrappers.length === 0 && p.suffix.length === 0) return "";
  const parts: string[] = [];
  if (p.envAfter && p.suffix.includes(p.envAfter)) {
    const at = p.suffix.indexOf(p.envAfter);
    if (p.wrappers.length > 0) parts.push(...p.wrappers, COMMAND);
    parts.push(...p.suffix.slice(0, at + 1), ...p.envs.map((e) => envToken(e.name, e.value)), ...p.suffix.slice(at + 1));
    return parts.join(" ");
  }
  const assignments = p.envs.map((e) => envToken(e.name, e.value));
  const env = p.wrappers.findIndex(word => ENV_COMMAND.test(word));
  if (env >= 0) {
    // Wrappers can be added or removed before env, but assignments must stay on their original side.
    const original = tokenize(p.raw).tokens;
    for (const token of original.slice(0, original.indexOf(p.wrappers[env]))) {
      const index = assignments.indexOf(token);
      if (index >= 0) parts.push(...assignments.splice(index, 1));
    }
    const at = envAssignmentIndex(p.wrappers, env + 1);
    parts.push(...p.wrappers.slice(0, at), ...assignments, ...p.wrappers.slice(at));
  } else {
    parts.push(...assignments, ...p.wrappers);
  }
  // Emit the token when anything must run before the game, or the source had it.
  if (p.hasCommand || p.envs.length > 0 || p.wrappers.length > 0) parts.push(COMMAND);
  parts.push(...p.suffix);
  return parts.join(" ");
}

/** How launch options are put together, with none of their text, for the diary. */
export function launchShape(launch: string, appid?: string): string {
  if (!launch.trim()) return "empty";
  const parsed = parse(launch, appid);
  if (parsed.malformed) return unreadableCause(launch, appid);
  const command = !parsed.hasCommand ? "no_command" : parsed.envs.length || parsed.wrappers.length ? "command" : "command_first";
  return `${command} env=${parsed.envs.length} wrappers=${parsed.wrappers.length} args=${parsed.suffix.length}`;
}

/** Steam doesn't start a shortcut whose options begin with %command%; there it means the same as leaving it out. */
export function shortcutLaunch(launch: string): string {
  const { hasCommand, envs, wrappers } = parse(launch);
  return hasCommand && !envs.length && !wrappers.length ? launch.replace(/^\s*%command%\s*/, "") : launch;
}

// ---- Immutable token primitives (the catalog composes with these) ----------

export function getEnv(p: Parsed, name: string): string | null {
  const e = p.envs.find((v) => v.name === name);
  return e ? e.value : null;
}

export function setEnv(p: Parsed, name: string, value: string | null): Parsed {
  const envs = p.envs.filter((v) => v.name !== name);
  if (value !== null) envs.push({ name, value });
  return { ...p, envs };
}

export function hasWrapper(p: Parsed, token: string): boolean {
  return p.wrappers.includes(token);
}

// Armada's launcher hands off with os.execv, so a bare name after it ("gamemoderun")
// is never resolved through PATH and the game fails to start.
const EXEC_PATH_ONLY_LAUNCHERS = new Set(["armada-game-launch"]);

function innerLauncherIndex(wrappers: string[]): number {
  return wrappers.findIndex((w) => w === SKSE_WRAPPER || EXEC_PATH_ONLY_LAUNCHERS.has(w.slice(w.lastIndexOf("/") + 1)));
}

/** Append a wrapper (kept if already present). Callers add known wrappers in
 *  their canonical outer→inner order, so appending yields the right chain while
 *  any pre-existing (unknown) wrapper stays outermost. SKSE must wrap Steam’s
 *  command directly, and launchers that only exec absolute paths also stay inside. */
export function addWrapper(p: Parsed, token: string): Parsed {
  const existing = p.wrappers.indexOf(token);
  if (token === SKSE_WRAPPER) return existing >= 0 ? p : { ...p, wrappers: [...p.wrappers, token] };
  const launcher = innerLauncherIndex(p.wrappers);
  if (launcher < 0 || (existing >= 0 && existing < launcher)) {
    return existing >= 0 ? p : { ...p, wrappers: [...p.wrappers, token] };
  }
  const others = p.wrappers.filter((w) => w !== token);
  const at = innerLauncherIndex(others);
  return { ...p, wrappers: [...others.slice(0, at), token, ...others.slice(at)] };
}

// env stops parsing options at the first assignment.
function envAssignmentIndex(words: string[], i: number): number {
  while (words[i]?.startsWith("-")) {
    const option = words[i++];
    if (option === "--") break;
    if (["-u", "--unset", "-C", "--chdir", "-S", "--split-string", "-a", "--argv0"].includes(option)) i++;
  }
  return i;
}

function wrapperToken(token: string, word: string, previous: string | undefined): boolean {
  return word === token || (token === "mangohud" && previous === token && word === "--dlsym");
}

/** Leave assignments inside launchers such as `env -i` in their original position. */
export function withoutMangoHud(p: Parsed): string {
  const { tokens } = tokenize(p.raw);
  const command = tokens.indexOf(COMMAND);
  const kept = tokens.filter((word, i) => i >= command ||
    (word !== "MANGOHUD=1" && !wrapperToken("mangohud", word, tokens[i - 1])));
  if (kept.length === 1 && kept[0] === COMMAND) return "";
  return kept.join(" ");
}

export function removeWrapper(p: Parsed, token: string): Parsed {
  const wrappers = p.wrappers.filter((w, i, all) => !wrapperToken(token, w, all[i - 1]));
  return { ...p, wrappers };
}

export function hasArg(p: Parsed, flag: string): boolean {
  return p.suffix.includes(flag);
}

export function addArg(p: Parsed, flag: string): Parsed {
  if (p.suffix.includes(flag)) return p;
  return { ...p, suffix: [...p.suffix, flag] };
}

export function removeArg(p: Parsed, flag: string): Parsed {
  return { ...p, suffix: p.suffix.filter((a) => a !== flag) };
}
