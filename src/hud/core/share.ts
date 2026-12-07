import { MAX_PIECES } from "./editor";
import { normalizeLayout } from "./normalize";
import type { HudLayout } from "./types";

/** Versioned prefix: a code from a newer format is refused with a clear reason instead of misread. */
export const SHARE_PREFIX = "PDCHUD1:";
const MAX_CODE = 24000;

export type ImportResult = { ok: true; layout: HudLayout } | { ok: false; reason: "empty" | "format" | "version" | "broken" | "tooBig" | "noPieces" };

function toBase64Url(text: string): string {
  const bytes = new TextEncoder().encode(text);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fromBase64Url(code: string): string {
  const padded = code.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(code.length / 4) * 4, "=");
  const binary = atob(padded);
  return new TextDecoder("utf-8", { fatal: true }).decode(Uint8Array.from(binary, (char) => char.charCodeAt(0)));
}

/** The design as a short string to paste elsewhere: no id, only what makes it look and work the way it does. */
export function encodeLayout(layout: HudLayout): string {
  const { id: _id, ...rest } = layout;
  return SHARE_PREFIX + toBase64Url(JSON.stringify(rest));
}

/** Reads a code through the same cleaning the settings file gets, so a pasted design can never be malformed. */
export function decodeLayout(input: string, id: string): ImportResult {
  const code = input.replace(/\s+/g, "");
  if (!code) return { ok: false, reason: "empty" };
  if (code.length > MAX_CODE) return { ok: false, reason: "tooBig" };
  if (!code.startsWith("PDCHUD")) return { ok: false, reason: "format" };
  if (!code.startsWith(SHARE_PREFIX)) return { ok: false, reason: "version" };
  let raw: unknown;
  try {
    raw = JSON.parse(fromBase64Url(code.slice(SHARE_PREFIX.length)));
  } catch {
    return { ok: false, reason: "broken" };
  }
  const layout = normalizeLayout(id, raw);
  if (!layout) return { ok: false, reason: "broken" };
  if (!layout.pieces.length) return { ok: false, reason: "noPieces" };
  return { ok: true, layout: { ...layout, pieces: layout.pieces.slice(0, MAX_PIECES) } };
}
