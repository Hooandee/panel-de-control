import { validShortcut } from "../../platform/keyboardShortcut";
import { DEFAULT_GALLERY, GALLERY_IDS, isExperience, successorOf } from "./gallery";
import { DEFAULT_GAP, MAX_LAYOUTS, MAX_PIECES } from "./limits";
import { FINISHES, FONTS, FRAMES, METRICS, SHAPES, type Anchor, type HudLayout, type HudPiece, type HudSettings, type PieceStyle, type Shape } from "./types";

/** TypeScript twin of py_modules/hud_v2/model.py: the same limits and the same cleaning, checked against the shared fixtures. */
const TEXT_SHAPES: readonly Shape[] = ["text", "pill"];
const ANCHORS: readonly Anchor[] = ["tl", "tr", "bl", "br", "tc", "bc"];
const SHADOWS = ["none", "soft", "glow"] as const;
const MAX_STOPS = 6;
const MAX_TEXT = 60;
const HEX = /^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$/;

type Raw = Record<string, unknown>;
const isObject = (value: unknown): value is Raw => typeof value === "object" && value !== null && !Array.isArray(value);
const isNumber = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value);
const number = (value: unknown, low: number, high: number, fallback: number): number => (isNumber(value) ? Math.min(high, Math.max(low, value)) : fallback);
const choice = <T extends string>(value: unknown, options: readonly T[], fallback: T): T => (options.includes(value as T) ? (value as T) : fallback);
const color = (value: unknown): string | null => (typeof value === "string" && HEX.test(value) ? value.toLowerCase() : null);
const text = (value: unknown, limit: number): string | null => (typeof value === "string" ? value.slice(0, limit) : null);

function normalizeStyle(input: unknown): PieceStyle {
  const raw: Raw = isObject(input) ? input : {};
  const style: PieceStyle = {
    font: choice(raw.font, FONTS, "inter"),
    size: number(raw.size, 1, 20, 3),
    color: color(raw.color) ?? "#ffffff",
    opacity: number(raw.opacity, 0, 1, 1),
    radius: number(raw.radius, 0, 100, 0),
    shadow: choice(raw.shadow, SHADOWS, "none"),
    label: typeof raw.label === "boolean" ? raw.label : true,
    unit: typeof raw.unit === "boolean" ? raw.unit : true,
  };
  for (const key of ["bg", "border", "accent", "tag"] as const) {
    const value = color(raw[key]);
    if (value) style[key] = value;
  }
  const skew = number(raw.skew, -45, 45, 0);
  if (skew) style.skew = skew;
  if (raw.grid === "graticule") style.grid = "graticule";
  if (raw.scrim === true) style.scrim = true;
  if (raw.lower === true) style.lower = true;
  if (FINISHES.includes(raw.finish as never)) style.finish = raw.finish as PieceStyle["finish"];
  if (FRAMES.includes(raw.frame as never)) style.frame = raw.frame as PieceStyle["frame"];
  if (raw.labelAbove === true) style.labelAbove = true;
  const stops = isObject(raw.colorRule) && Array.isArray(raw.colorRule.stops) ? raw.colorRule.stops : null;
  if (stops) {
    const clean = stops
      .filter((stop): stop is Raw => isObject(stop) && isNumber(stop.at) && color(stop.color) !== null)
      .map((stop) => ({ at: stop.at as number, color: color(stop.color) as string }))
      .slice(0, MAX_STOPS)
      .sort((a, b) => a.at - b.at);
    if (clean.length) style.colorRule = { stops: clean };
  }
  return style;
}

function normalizePiece(raw: unknown): HudPiece | null {
  if (!isObject(raw) || typeof raw.id !== "string" || !raw.id) return null;
  const base = { id: raw.id.slice(0, 40) };
  let kind: HudPiece["kind"];
  let metric: HudPiece["metric"];
  let label: string | null = null;
  if (raw.kind === "metric") {
    if (!METRICS.includes(raw.metric as never) || !SHAPES.includes(raw.shape as never)) return null;
    kind = "metric";
    metric = raw.metric as HudPiece["metric"];
    label = text(raw.text, MAX_TEXT) || null;
  } else if (raw.kind === "text") {
    label = text(raw.text, MAX_TEXT);
    if (label === null || !TEXT_SHAPES.includes(raw.shape as never)) return null;
    kind = "text";
  } else return null;
  const piece: HudPiece = {
    ...base, kind, ...(metric ? { metric } : {}), ...(label !== null && (kind === "text" || label) ? { text: label } : {}),
    shape: raw.shape as Shape,
    x: number(raw.x, 0, 1, 0),
    y: number(raw.y, 0, 1, 0),
    anchor: choice(raw.anchor, ANCHORS, "tl"),
    style: normalizeStyle(raw.style),
  };
  const group = text(raw.group, 20);
  if (group) piece.group = group;
  if (raw.hidden === true) piece.hidden = true;
  if (kind === "metric" && METRICS.includes(raw.fallback as never)) piece.fallback = raw.fallback as HudPiece["fallback"];
  const pairWith = text(raw.pairWith, 40);
  if (pairWith) piece.pairWith = pairWith;
  return piece;
}

export function normalizeLayout(key: string, raw: unknown): HudLayout | null {
  if (!isObject(raw)) return null;
  const pieces = (Array.isArray(raw.pieces) ? raw.pieces : []).map(normalizePiece).filter((piece): piece is HudPiece => piece !== null).slice(0, MAX_PIECES);
  const layout: HudLayout = { id: key, name: text(raw.name, 40) || "HUD", mode: choice(raw.mode, ["stack", "free"] as const, "free"), pieces };
  if (raw.flow === "column") layout.flow = "column";
  const gap = number(raw.gap, 0, 10, DEFAULT_GAP);
  if (gap !== DEFAULT_GAP) layout.gap = gap;
  return layout;
}

export function normalizeSettings(raw: unknown): HudSettings {
  const defaults: HudSettings = { version: 1, enabled: false, mode: "classic", active: `gallery:${DEFAULT_GALLERY}`, rateHz: 2, layouts: {} };
  if (!isObject(raw) || (raw.version ?? 1) !== 1) return defaults;
  const layouts: Record<string, HudLayout> = {};
  for (const [key, value] of Object.entries(isObject(raw.layouts) ? raw.layouts : {})) {
    if (Object.keys(layouts).length >= MAX_LAYOUTS) break;
    const layout = key ? normalizeLayout(key.slice(0, 40), value) : null;
    if (layout) layouts[layout.id] = layout;
  }
  const successor = typeof raw.active === "string" && raw.active.startsWith("gallery:") ? successorOf(raw.active.slice(8)) : undefined;
  const active = successor ? `gallery:${successor}` : raw.active;
  const gallery = typeof active === "string" && active.startsWith("gallery:") && (GALLERY_IDS as readonly string[]).includes(active.slice(8));
  return {
    version: 1,
    enabled: raw.enabled === true,
    mode: choice(raw.mode, ["v2", "classic"] as const, "classic"),
    active: typeof active === "string" && (gallery || Object.prototype.hasOwnProperty.call(layouts, active)) ? active : defaults.active,
    rateHz: Math.trunc(number(raw.rateHz, 1, 4, 2)),
    layouts,
    ...(validShortcut(raw.shortcut) ? { shortcut: raw.shortcut } : {}),
    ...(gallery && isExperience(String(active).slice(8)) && typeof raw.skin === "string" && (GALLERY_IDS as readonly string[]).includes(raw.skin) && `gallery:${raw.skin}` !== active ? { skin: raw.skin } : {}),
  };
}
