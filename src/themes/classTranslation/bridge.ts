import { STEAM_CLASS_BRIDGE_KEY } from "../../platform/steamClass";
export { STEAM_CLASS_BRIDGE_KEY };

export type SteamBundler = "vite" | "webpack" | "unknown";

export interface ClassMapData {
  schemaVersion?: number;
  stable?: { manifest?: string; clstamp?: string };
  beta?: { manifest?: string; clstamp?: string };
  map: Readonly<Record<string, string>>;
  aliases?: Readonly<Record<string, string>>;
}

export interface SteamClassBridgeDiagnostics {
  bundler: SteamBundler;
  clstamp: string | null;
  stableClstamp: string | null;
  betaClstamp: string | null;
  entries: number;
  aliases: number;
}

export interface SteamClassCoverage {
  seen: number;
  known: number;
  covers: boolean;
}

/** Hashed class tokens: stable (`_?` 20-22 chars), legible (`module_Name_xxxxx`) or beta (11 chars and a dash). */
const SAMPLED_TOKEN = /^(?:_?[A-Za-z0-9_-]{20,22}|[A-Za-z0-9]+_[A-Za-z0-9]+_[A-Za-z0-9_-]{4,6}|_?[A-Za-z0-9_-]{11}-)$/;
export const COVERAGE_MAX_SAMPLE = 400;
export const COVERAGE_MIN_SAMPLE = 30;

export interface SteamClassBridge {
  readonly version: 1;
  readonly bundler: SteamBundler;
  readonly clstamp: string | null;
  translate(stableHash: string): string;
  selector(selector: string): string;
  translateClassMaps(maps: readonly Readonly<Record<string, string>>[]): readonly Readonly<Record<string, string>>[];
  diagnostics(): SteamClassBridgeDiagnostics;
  /** Samples hashed class tokens on a Steam document and counts the ones the class map knows. */
  coverage(document: Document | null | undefined): SteamClassCoverage | null;
}

type BridgeScope = typeof globalThis & {
  webpackChunksteamui?: unknown;
  CLSTAMP?: unknown;
  document?: Document;
};

const IDENT_CHAR = /[A-Za-z0-9_-]/;

export function escapeIdent(value: string): string {
  let out = "";
  for (let index = 0; index < value.length; index += 1) {
    const char = value[index];
    const code = value.charCodeAt(index);
    if (code === 0) out += "�";
    else if (
      (code >= 1 && code <= 0x1f) || code === 0x7f
      || (index === 0 && code >= 0x30 && code <= 0x39)
      || (index === 1 && code >= 0x30 && code <= 0x39 && value[0] === "-")
    ) out += `\\${code.toString(16)} `;
    else if (index === 0 && value.length === 1 && char === "-") out += "\\-";
    else if (code >= 0x80 || IDENT_CHAR.test(char)) out += char;
    else out += `\\${char}`;
  }
  return out;
}

function skipComment(text: string, index: number): number {
  const end = text.indexOf("*/", index + 2);
  return end < 0 ? text.length : end + 2;
}

function skipString(text: string, index: number): number {
  const quote = text[index];
  let cursor = index + 1;
  while (cursor < text.length) {
    if (text[cursor] === "\\") cursor += 2;
    else if (text[cursor] === quote || text[cursor] === "\n") return cursor + 1;
    else cursor += 1;
  }
  return text.length;
}

function startsUrl(text: string, index: number): boolean {
  return text.slice(index, index + 4).toLowerCase() === "url("
    && (index === 0 || !(IDENT_CHAR.test(text[index - 1]) || text[index - 1] === "\\"));
}

// An unquoted url() body is opaque; a quoted one resumes at its string so the usual string skipping applies.
function skipUrl(text: string, index: number): number {
  let cursor = index + 4;
  while (cursor < text.length && /\s/.test(text[cursor])) cursor += 1;
  if (text[cursor] === "\"" || text[cursor] === "'") return cursor;
  while (cursor < text.length && text[cursor] !== ")") cursor += text[cursor] === "\\" ? 2 : 1;
  return Math.min(cursor + 1, text.length);
}

// Same threshold as the Python and C# translators: shorter fragments are too ambiguous to map.
const MIN_FRAGMENT = 8;
const ATTRIBUTE_CLASS = /^\[\s*class\s*([~|^$*]?=)\s*(["']?)([^"'\]\s]+)\2(\s+[iIsS])?\s*\]$/;

function rewritePrelude(
  selector: string,
  className: (hash: string) => string | undefined,
  attribute?: (attribute: string) => string | undefined,
): string {
  let out = "";
  let index = 0;
  while (index < selector.length) {
    const char = selector[index];
    if (char === "/" && selector.startsWith("/*", index)) {
      const stop = skipComment(selector, index);
      out += selector.slice(index, stop);
      index = stop;
    } else if (char === "\"" || char === "'") {
      const stop = skipString(selector, index);
      out += selector.slice(index, stop);
      index = stop;
    } else if (char === "\\") {
      out += selector.slice(index, index + 2);
      index += 2;
    } else if (char === "[") {
      let stop = index + 1;
      while (stop < selector.length && selector[stop] !== "]") {
        if (selector[stop] === "\"" || selector[stop] === "'") stop = skipString(selector, stop);
        else stop += selector[stop] === "\\" ? 2 : 1;
      }
      stop = Math.min(stop + 1, selector.length);
      const text = selector.slice(index, stop);
      out += attribute?.(text) ?? text;
      index = stop;
    } else if (char === "." && index + 1 < selector.length) {
      let stop = index + 1;
      while (
        stop < selector.length
        && (IDENT_CHAR.test(selector[stop]) || selector[stop] === "\\" || selector.charCodeAt(stop) > 0x7f)
      ) stop += selector[stop] === "\\" ? 2 : 1;
      out += className(selector.slice(index + 1, stop)) ?? selector.slice(index, stop);
      index = stop;
    } else {
      out += char;
      index += 1;
    }
  }
  return out;
}

const AT_RULE = /^(?:\s|\/\*[\s\S]*?\*\/)*@([A-Za-z-]+)/;

/**
 * Rewrites class selectors in a selector list or a whole stylesheet. Declarations, comments, strings,
 * url() and at-rule preludes other than @scope stay as written.
 */
export function rewriteSelector(text: string, replace: (hash: string) => string | undefined, attribute?: (attribute: string) => string | undefined): string {
  const prelude = (segment: string): string => {
    const atRule = AT_RULE.exec(segment);
    return atRule && atRule[1].toLowerCase() !== "scope" ? segment : rewritePrelude(segment, replace, attribute);
  };
  let out = "";
  let start = 0;
  let index = 0;
  let sawTerminator = false;
  while (index < text.length) {
    const char = text[index];
    if (char === "/" && text.startsWith("/*", index)) {
      index = skipComment(text, index);
    } else if (char === "\"" || char === "'") {
      index = skipString(text, index);
    } else if (char === "\\") {
      index += 2;
    } else if ((char === "u" || char === "U") && startsUrl(text, index)) {
      index = skipUrl(text, index);
    } else if (char === "{" || char === ";" || char === "}") {
      sawTerminator = true;
      const segment = text.slice(start, index);
      out += char === "{" ? prelude(segment) : segment;
      out += char;
      index += 1;
      start = index;
    } else {
      index += 1;
    }
  }
  const rest = text.slice(start);
  return out + (sawTerminator ? rest : prelude(rest));
}

export function detectBundler(scope: BridgeScope): SteamBundler {
  if (Array.isArray(scope.webpackChunksteamui)) return "webpack";
  let hasModuleScript = false;
  try {
    hasModuleScript = Boolean(scope.document?.querySelector("script[type=module]"));
  } catch {
    hasModuleScript = false;
  }
  return hasModuleScript || scope.CLSTAMP !== undefined ? "vite" : "unknown";
}

function readClstamp(scope: BridgeScope): string | null {
  const value = scope.CLSTAMP;
  return typeof value === "string" || typeof value === "number" ? String(value) : null;
}

const EMPTY: ClassMapData = { map: {}, aliases: {} };

export function createSteamClassBridge(scope: BridgeScope, data: ClassMapData | null = null): SteamClassBridge {
  const source = data ?? EMPTY;
  const map = source.map ?? {};
  const aliases = source.aliases ?? {};
  let settled: SteamBundler | null = null;
  const bundler = (): SteamBundler => {
    if (settled) return settled;
    const detected = detectBundler(scope);
    if (detected !== "unknown") settled = detected;
    return detected;
  };
  const has = (table: Readonly<Record<string, string>>, key: string): boolean => (
    Object.prototype.hasOwnProperty.call(table, key)
  );
  const own = (hash: string): string | undefined => {
    if (has(map, hash)) return map[hash];
    return has(aliases, hash) ? aliases[hash] : undefined;
  };
  let betaNames: Set<string> | null = null;
  const knows = (token: string): boolean => {
    if (has(map, token) || has(aliases, token)) return true;
    betaNames ??= new Set([...Object.values(map), ...Object.values(aliases)]);
    return betaNames.has(token);
  };
  const coverage = (document: Document | null | undefined): SteamClassCoverage | null => {
    if (!document) return null;
    const tokens = new Set<string>();
    try {
      for (const element of Array.from(document.querySelectorAll("[class]"))) {
        for (const token of Array.from(element.classList)) {
          if (tokens.size >= COVERAGE_MAX_SAMPLE) break;
          if (SAMPLED_TOKEN.test(token)) tokens.add(token);
        }
        if (tokens.size >= COVERAGE_MAX_SAMPLE) break;
      }
    } catch {
      return null;
    }
    const known = Array.from(tokens).filter(knows).length;
    return { seen: tokens.size, known, covers: !(tokens.size >= COVERAGE_MIN_SAMPLE && known / tokens.size < 0.5) };
  };
  const translate = (hash: string): string => (bundler() === "vite" ? own(hash) ?? hash : hash);
  const fragments = new Map<string, string | undefined>();
  const betaOfFragment = (fragment: string): string | undefined => {
    if (!fragments.has(fragment)) {
      const hits = Object.keys(map).filter((key) => key.includes(fragment));
      fragments.set(fragment, hits.length === 1 ? map[hits[0]] : undefined);
    }
    return fragments.get(fragment);
  };
  const attribute = (value: string): string | undefined => {
    const match = ATTRIBUTE_CLASS.exec(value);
    const beta = match
      ? own(match[3]) ?? (match[1] === "*=" && match[3].length >= MIN_FRAGMENT ? betaOfFragment(match[3]) : undefined)
      : undefined;
    if (!match || beta === undefined) return undefined;
    const quote = match[2];
    const text = match[2] ? beta : escapeIdent(beta);
    const flag = match[4] ?? "";
    return `[class${match[1]}${quote}${text}${quote}${flag}]`;
  };
  const selector = (value: string): string => {
    const mode = bundler();
    if (mode === "webpack") return value;
    return rewriteSelector(value, (hash) => {
      const beta = own(hash);
      if (beta === undefined || beta === hash) return undefined;
      return mode === "vite" ? `.${escapeIdent(beta)}` : `:is(.${hash},.${escapeIdent(beta)})`;
    }, mode === "vite" ? attribute : undefined);
  };
  return Object.freeze({
    version: 1 as const,
    get bundler() { return bundler(); },
    get clstamp() { return readClstamp(scope); },
    translate,
    selector,
    translateClassMaps: (maps: readonly Readonly<Record<string, string>>[]) => (
      bundler() === "vite"
        ? maps.map((entry) => Object.freeze(Object.fromEntries(
          Object.entries(entry).map(([name, hash]) => [name, translate(hash)]),
        )))
        : maps
    ),
    coverage,
    diagnostics: (): SteamClassBridgeDiagnostics => ({
      bundler: bundler(),
      clstamp: readClstamp(scope),
      stableClstamp: source.stable?.clstamp ?? null,
      betaClstamp: source.beta?.clstamp ?? null,
      entries: Object.keys(map).length,
      aliases: Object.keys(aliases).length,
    }),
  });
}

export function installSteamClassBridge(scope: typeof globalThis, data: ClassMapData | null = null): () => void {
  const bridge = createSteamClassBridge(scope as BridgeScope, data);
  Object.defineProperty(scope, STEAM_CLASS_BRIDGE_KEY, {
    configurable: true,
    enumerable: false,
    value: bridge,
  });
  return () => {
    const holder = scope as unknown as Record<string, unknown>;
    if (holder[STEAM_CLASS_BRIDGE_KEY] === bridge) delete holder[STEAM_CLASS_BRIDGE_KEY];
  };
}

export function isClassMapData(value: unknown): value is ClassMapData {
  const map = (value as { map?: unknown } | null)?.map;
  return typeof map === "object" && map !== null && !Array.isArray(map);
}

export function getSteamClassBridge(scope: typeof globalThis = globalThis): SteamClassBridge | undefined {
  const bridge = (scope as unknown as Record<string, unknown>)[STEAM_CLASS_BRIDGE_KEY];
  return bridge && typeof bridge === "object" ? bridge as SteamClassBridge : undefined;
}
