import classMapData from "../../../data/steam-classes/map.json";

export const STEAM_CLASS_BRIDGE_KEY = "__pdcSteamClassBridge";

export type SteamBundler = "vite" | "webpack" | "unknown";

interface ClassMapFile {
  schemaVersion: number;
  stable: { manifest?: string; clstamp?: string };
  beta: { manifest?: string; clstamp?: string };
  map: Readonly<Record<string, string>>;
}

export interface SteamClassBridgeDiagnostics {
  bundler: SteamBundler;
  clstamp: string | null;
  stableClstamp: string | null;
  betaClstamp: string | null;
  entries: number;
}

export interface SteamClassBridge {
  readonly version: 1;
  readonly bundler: SteamBundler;
  readonly clstamp: string | null;
  translate(stableHash: string): string;
  selector(selector: string): string;
  translateClassMaps(maps: readonly Readonly<Record<string, string>>[]): readonly Readonly<Record<string, string>>[];
  diagnostics(): SteamClassBridgeDiagnostics;
}

type BridgeScope = typeof globalThis & {
  webpackChunksteamui?: unknown;
  CLSTAMP?: unknown;
  document?: Document;
};

const data = classMapData as ClassMapFile;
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

/** Rewrites `.hash` class tokens in a selector; strings, comments, escapes and attribute selectors stay as written. */
export function rewriteSelector(selector: string, replace: (hash: string) => string | undefined): string {
  let out = "";
  let index = 0;
  while (index < selector.length) {
    const char = selector[index];
    if (char === "/" && selector.startsWith("/*", index)) {
      const end = selector.indexOf("*/", index + 2);
      const stop = end < 0 ? selector.length : end + 2;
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
      out += selector.slice(index, stop);
      index = stop;
    } else if (char === "." && index + 1 < selector.length) {
      let stop = index + 1;
      while (
        stop < selector.length
        && (IDENT_CHAR.test(selector[stop]) || selector[stop] === "\\" || selector.charCodeAt(stop) > 0x7f)
      ) stop += selector[stop] === "\\" ? 2 : 1;
      const replacement = replace(selector.slice(index + 1, stop));
      out += replacement ?? selector.slice(index, stop);
      index = stop;
    } else {
      out += char;
      index += 1;
    }
  }
  return out;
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

export function createSteamClassBridge(
  scope: BridgeScope,
  map: Readonly<Record<string, string>> = data.map,
): SteamClassBridge {
  let settled: SteamBundler | null = null;
  const bundler = (): SteamBundler => {
    if (settled) return settled;
    const detected = detectBundler(scope);
    if (detected !== "unknown") settled = detected;
    return detected;
  };
  const own = (hash: string): string | undefined => (
    Object.prototype.hasOwnProperty.call(map, hash) ? map[hash] : undefined
  );
  const translate = (hash: string): string => (bundler() === "vite" ? own(hash) ?? hash : hash);
  const selector = (value: string): string => {
    const mode = bundler();
    if (mode === "webpack") return value;
    return rewriteSelector(value, (hash) => {
      const beta = own(hash);
      if (beta === undefined || beta === hash) return undefined;
      return mode === "vite" ? `.${escapeIdent(beta)}` : `:is(.${hash},.${escapeIdent(beta)})`;
    });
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
    diagnostics: (): SteamClassBridgeDiagnostics => ({
      bundler: bundler(),
      clstamp: readClstamp(scope),
      stableClstamp: data.stable.clstamp ?? null,
      betaClstamp: data.beta.clstamp ?? null,
      entries: Object.keys(map).length,
    }),
  });
}

export function installSteamClassBridge(scope: typeof globalThis): () => void {
  const bridge = createSteamClassBridge(scope as BridgeScope);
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

export function getSteamClassBridge(scope: typeof globalThis = globalThis): SteamClassBridge | undefined {
  const bridge = (scope as unknown as Record<string, unknown>)[STEAM_CLASS_BRIDGE_KEY];
  return bridge && typeof bridge === "object" ? bridge as SteamClassBridge : undefined;
}
