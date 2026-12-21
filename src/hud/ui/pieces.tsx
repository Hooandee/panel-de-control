import { FC, useCallback, useEffect, useId, useLayoutEffect, useRef, type CSSProperties } from "react";

import { DASH, LABELS, colorFor, formatValue, fraction, graphTop, rangeOf } from "../core/format";
import type { PieceGroup } from "../core/groups";
import { isFrameMargin, type FontId, type HudPiece, type HudSnapshot, type PieceStyle } from "../core/types";
import { COMPANION, FONT_FAMILY, FONT_STYLE, FONT_WEIGHT } from "./fonts";
import { drawGraph, refsOf } from "./graphDraw";
import { BatteryGlyph } from "../../components/BatteryGlyph";
import { HUD_V2_STRINGS } from "./strings";

export interface LiveSource {
  latest(): HudSnapshot | null;
  subscribe(listener: (snapshot: HudSnapshot) => void): () => void;
}

const HISTORY = 60;

function useLive(source: LiveSource, apply: (snapshot: HudSnapshot | null) => void): void {
  useLayoutEffect(() => {
    apply(source.latest());
    return source.subscribe(apply);
  }, [source, apply]);
}

function valueOf(piece: HudPiece, snapshot: HudSnapshot | null): number | null {
  if (!piece.metric || !snapshot) return null;
  const value = snapshot.values[piece.metric];
  if (value == null) return null;
  return isFrameMargin(piece.metric) ? Math.sign(value) * Math.round(Math.abs(value) * 10) / 10 : value;
}

const clocks = new Map<string, Intl.DateTimeFormat>();

function clockText(locale: string): string {
  let format = clocks.get(locale);
  if (!format) {
    format = new Intl.DateTimeFormat(locale, { hour: "2-digit", minute: "2-digit" });
    clocks.set(locale, format);
  }
  return format.format(new Date());
}

const dates = new Map<string, Intl.DateTimeFormat>();
function dateText(locale: string): string {
  let format = dates.get(locale);
  if (!format) {
    format = new Intl.DateTimeFormat(locale, { weekday: "short", day: "numeric", month: "short" });
    dates.set(locale, format);
  }
  return format.format(new Date());
}

function textOf(piece: HudPiece, value: number | null, locale: string, snapshot?: HudSnapshot | null): { text: string; unit: string } {
  // The generator's name is part of the reading: "LSFG 4.0 ×2" is what tells the models apart.
  if (piece.metric === "fg_mult" && snapshot?.framegen?.model) return { text: value !== null ? `${snapshot.framegen.model} ×${value}` : snapshot.framegen.model, unit: "" };
  if (piece.metric === "clock") return { text: clockText(locale), unit: "" };
  if (piece.metric === "date") return { text: dateText(locale), unit: "" };
  return piece.metric ? formatValue(piece.metric, value, locale) : { text: piece.text ?? "", unit: "" };
}

/** One percent of the surface height: the screen in game, the preview box in the HUD section. */
const vh = (value: number) => `calc(var(--pdc-hud-u, 1vh) * ${value})`;

/** Where a piece sits in a column group without gap: the group paints one plate, so the pieces draw none of their own. */
export type Joint = "first" | "middle" | "last";

const SHADOWS: Record<string, (color: string) => string | undefined> = {
  glow: (color) => `0 0 0.18em ${color}b3, 0 0 0.55em ${color}66`,
  soft: () => "0 0 0.12em rgba(0,0,0,0.7), 0 0.08em 0.25em rgba(0,0,0,0.65)",
};

const BAR = "0.22em";

const rgb = (color: string) => color.slice(0, 7);

/** The paper's fibre as two fine weaves of faint lines and a soft light falling from the top: static, so it is never
 *  redrawn while the values tick. */
const GRAIN = `repeating-linear-gradient(87deg, rgba(90,66,40,0.05) 0 ${vh(0.05)}, rgba(0,0,0,0) ${vh(0.05)} ${vh(0.19)}), repeating-linear-gradient(3deg, rgba(255,255,255,0.18) 0 ${vh(0.04)}, rgba(0,0,0,0) ${vh(0.04)} ${vh(0.23)}), linear-gradient(180deg, rgba(255,255,255,0.22), rgba(120,90,50,0.06))`;

/**
 * The plate's surface. The overlay window cannot see the game's pixels and must stay cheap while a game runs, so
 * every material is drawn with static gradients and shadows: no blur, no filters, nothing animated.
 * - glass: a tinted body, a bright rim along the top edge, a softer one at the bottom and a lift shadow.
 * - crt: the dark screen of a terminal, scanlines, a faint phosphor bloom and dark corners.
 * - lcd: a reflective panel sunk in a dark bezel; the figures cast a faint shadow on the reflector behind them.
 * - vfd: a vacuum fluorescent display, its control mesh in front of a dark teal glass, the figures glowing.
 * - nixie: tube glass over a honeycomb anode, a warm halo behind the glowing figures and a reflection down one side.
 * - brushed: brushed aluminium, a sheen across the grain and figures stamped into it.
 * - paper: printed card with its grain, resting on the screen with a short shadow.
 * - enamel: a glossy candy-coloured plate with a highlight on its upper half and a lip underneath.
 * - holo: a projected panel, scanlines, its edge split into two colours and a halo of its own light.
 * - hazard: a dark plate under a band of yellow and black stripes.
 * - tube: a bent neon tube for an outline, a hot white core inside it and its colored light spilling out.
 * - bevel: a raised grey plate of a classic desktop, light on the top and left edges, shade on the others.
 */
export function surfaceOf(style: PieceStyle): CSSProperties {
  const c = rgb(style.color);
  switch (style.finish) {
    case "glass": return {
      background: `linear-gradient(180deg, rgba(255,255,255,0.32) 0%, rgba(255,255,255,0.1) 44%, rgba(255,255,255,0.03) 56%, rgba(255,255,255,0.14) 100%), ${style.bg ?? "rgba(24,30,42,0.4)"}`,
      boxShadow: `inset 0 ${vh(0.16)} ${vh(0.08)} rgba(255,255,255,0.6), inset 0 ${vh(-0.12)} ${vh(0.35)} rgba(255,255,255,0.22), inset 0 0 0 ${vh(0.1)} rgba(255,255,255,0.2), 0 ${vh(0.5)} ${vh(1.8)} rgba(0,0,0,0.3)`,
      textShadow: "0 0.04em 0.18em rgba(0,0,0,0.35)",
    };
    case "crt": return {
      background: `repeating-linear-gradient(180deg, rgba(0,0,0,0) 0 ${vh(0.18)}, rgba(0,0,0,0.42) ${vh(0.18)} ${vh(0.36)}), radial-gradient(120% 140% at 50% 35%, ${c}1f, rgba(0,0,0,0) 62%), ${style.bg ?? "#000000"}`,
      boxShadow: `inset 0 0 ${vh(1.6)} rgba(0,0,0,0.85)`,
    };
    case "lcd": return {
      background: `linear-gradient(180deg, rgba(255,255,255,0.22) 0%, rgba(255,255,255,0.04) 38%, rgba(0,0,0,0.05) 100%), ${style.bg ?? "#a9b49b"}`,
      boxShadow: `inset 0 ${vh(0.3)} ${vh(0.45)} rgba(0,0,0,0.38), inset 0 ${vh(-0.1)} 0 rgba(255,255,255,0.25), 0 0 0 ${vh(0.38)} ${style.border ?? "#1d201c"}, 0 ${vh(0.5)} ${vh(1.4)} rgba(0,0,0,0.35)`,
      textShadow: "0.05em 0.07em 0 rgba(0,0,0,0.16)",
    };
    case "vfd": return {
      background: `radial-gradient(circle at 50% 50%, rgba(255,255,255,0.07) 0 28%, rgba(0,0,0,0) 34%) 0 0 / ${vh(0.42)} ${vh(0.42)}, linear-gradient(180deg, rgba(255,255,255,0.08), rgba(255,255,255,0) 40%), radial-gradient(100% 120% at 50% 50%, ${c}24, rgba(0,0,0,0) 70%), ${style.bg ?? "#041312"}`,
      boxShadow: `inset 0 0 ${vh(1.2)} rgba(0,0,0,0.9), 0 0 0 ${vh(0.14)} rgba(255,255,255,0.06)`,
      textShadow: `0 0 0.06em ${c}, 0 0 0.22em ${c}b3, 0 0 0.6em ${c}55`,
    };
    case "nixie": return {
      background: `linear-gradient(180deg, rgba(0,0,0,0) calc(100% - 0.3em), rgba(255,214,170,0.28) calc(100% - 0.3em), rgba(255,214,170,0.28) calc(100% - 0.26em), #2b1e16 calc(100% - 0.26em), #0c0705), linear-gradient(90deg, rgba(255,255,255,0) 6%, rgba(255,255,255,0.09) 10%, rgba(255,255,255,0) 16%), radial-gradient(circle, rgba(255,190,140,0.1) 0 32%, rgba(0,0,0,0) 40%) 0 0 / ${vh(0.5)} ${vh(0.44)}, radial-gradient(circle, rgba(255,190,140,0.1) 0 32%, rgba(0,0,0,0) 40%) ${vh(0.25)} ${vh(0.22)} / ${vh(0.5)} ${vh(0.44)}, radial-gradient(70% 90% at 50% 55%, ${c}38, rgba(0,0,0,0) 72%), ${style.bg ?? "#140b07"}`,
      boxShadow: `inset 0 ${vh(0.2)} ${vh(0.3)} rgba(255,255,255,0.12), inset 0 0 ${vh(1.4)} rgba(0,0,0,0.8), 0 ${vh(0.4)} ${vh(1.2)} rgba(0,0,0,0.4)`,
      textShadow: `0 0 0.04em #fff6e0, 0 0 0.16em ${c}, 0 0 0.5em ${c}99, 0 0 1em ${c}44`,
    };
    case "brushed": return {
      background: `linear-gradient(100deg, rgba(255,255,255,0) 22%, rgba(255,255,255,0.42) 42%, rgba(255,255,255,0) 58%), repeating-linear-gradient(180deg, rgba(255,255,255,0.12) 0 ${vh(0.06)}, rgba(0,0,0,0.05) ${vh(0.06)} ${vh(0.13)}, rgba(255,255,255,0.04) ${vh(0.13)} ${vh(0.2)}), linear-gradient(180deg, #eef0f2, ${style.bg ?? "#b4bac1"})`,
      boxShadow: `inset 0 ${vh(0.12)} 0 rgba(255,255,255,0.85), inset 0 ${vh(-0.14)} 0 rgba(0,0,0,0.22), 0 ${vh(0.45)} ${vh(1.2)} rgba(0,0,0,0.45)`,
      textShadow: "0 0.035em 0 rgba(255,255,255,0.7), 0 -0.02em 0 rgba(0,0,0,0.25)",
    };
    case "paper": return {
      background: `${GRAIN}, ${style.bg ?? "#f2ede2"}`,
      boxShadow: `0 ${vh(0.12)} ${vh(0.1)} rgba(0,0,0,0.25), 0 ${vh(0.6)} ${vh(1.4)} rgba(0,0,0,0.28)`,
    };
    case "enamel": return {
      background: `linear-gradient(180deg, rgba(255,255,255,0.6) 0%, rgba(255,255,255,0.16) 46%, rgba(255,255,255,0) 54%), ${style.bg ?? "#ffc4d8"}`,
      boxShadow: `inset 0 ${vh(-0.32)} 0 rgba(0,0,0,0.1), inset 0 ${vh(0.1)} 0 rgba(255,255,255,0.7), 0 ${vh(0.4)} 0 rgba(0,0,0,0.18), 0 ${vh(0.9)} ${vh(1.4)} rgba(0,0,0,0.22)`,
    };
    case "holo": return {
      background: `repeating-linear-gradient(180deg, ${c}1a 0 ${vh(0.1)}, rgba(0,0,0,0) ${vh(0.1)} ${vh(0.32)}), linear-gradient(180deg, ${c}30, ${c}08 60%, ${c}22), ${style.bg ?? "#06182c8c"}`,
      boxShadow: `inset 0 0 0 ${vh(0.1)} ${c}b3, ${vh(-0.14)} 0 0 #ff3ec870, ${vh(0.14)} 0 0 #3ef0ff70, 0 0 ${vh(1.4)} ${c}40`,
      textShadow: `0 0 0.12em ${c}cc, 0.04em 0 0 #ff3ec855, -0.04em 0 0 #3ef0ff55`,
    };
    case "hazard": return {
      background: `repeating-linear-gradient(-45deg, #ffd400 0 ${vh(0.55)}, #141414 ${vh(0.55)} ${vh(1.1)}) top left / 100% 0.2em no-repeat, ${style.bg ?? "#141414"}`,
      boxShadow: `0 ${vh(0.4)} ${vh(1.2)} rgba(0,0,0,0.4)`,
    };
    case "tube": {
      const glow = rgb(style.border ?? style.color);
      return {
        background: `radial-gradient(120% 160% at 50% 50%, ${glow}26, rgba(0,0,0,0) 70%), ${style.bg ?? "rgba(8,2,18,0.3)"}`,
        border: `${vh(0.24)} solid ${glow}`,
        boxShadow: `0 0 ${vh(0.5)} ${glow}, 0 0 ${vh(1.8)} ${glow}99, inset 0 0 ${vh(0.9)} ${glow}66, inset 0 0 0 ${vh(0.06)} rgba(255,255,255,0.55)`,
        textShadow: `0 0 0.04em #ffffff, 0 0 0.14em ${c}, 0 0 0.42em ${c}cc, 0 0 0.9em ${c}66`,
      };
    }
    case "bevel": {
      const edge = vh(0.22);
      return {
        background: `linear-gradient(180deg, rgba(255,255,255,0.08), rgba(0,0,0,0.05)), ${style.bg ?? "#c3c3c3"}`,
        boxShadow: `inset -${edge} -${edge} 0 #0a0a0a, inset ${edge} ${edge} 0 #ffffff, inset -${vh(0.44)} -${vh(0.44)} 0 #808080, inset ${vh(0.44)} ${vh(0.44)} 0 #dfdfdf`,
        textShadow: "none",
      };
    }
    default: return { background: style.bg };
  }
}

const CORNER = "0.48em";

/** Corner brackets as four pairs of strokes drawn over the plate, in the border colour (the accent without one). */
function bracketsOf(style: PieceStyle): string {
  const ink = style.border ?? style.accent ?? style.color;
  const line = `linear-gradient(${ink}, ${ink})`;
  const thick = vh(Math.max(0.16, style.size * 0.05));
  return (["top left", "top right", "bottom left", "bottom right"] as const)
    .flatMap((corner) => [`${line} ${corner} / ${CORNER} ${thick} no-repeat`, `${line} ${corner} / ${thick} ${CORNER} no-repeat`])
    .join(", ");
}

const CHAMFER = "0.42em";
const CHAMFER_PATH = `polygon(${CHAMFER} 0, 100% 0, 100% calc(100% - ${CHAMFER}), calc(100% - ${CHAMFER}) 100%, 0 100%, 0 ${CHAMFER})`;

/** The plate as drawn: its material, then the frame over it. A chamfered plate loses its drop shadow to the cut, so it has none. */
export function plateLook(style: PieceStyle): CSSProperties {
  const surface = surfaceOf(style);
  if (style.frame === "brackets") {
    const under = surface.background ? `, ${surface.background as string}` : "";
    return { ...surface, background: `${bracketsOf(style)}${under}` };
  }
  if (style.frame === "chamfer") return { ...surface, boxShadow: undefined, clipPath: CHAMFER_PATH };
  return surface;
}

/** Plate padding in screen units, so it follows the piece's size and lands on the same pixels at any resolution. Sides take about twice the top and bottom, which the line box already pads. */
const padOf = (piece: HudPiece, joint?: Joint): string => {
  const { size } = piece.style;
  const side = vh(size * 0.55);
  const edge = vh(size * 0.26);
  const inner = vh(size * 0.12);
  if (!joint) return `${edge} ${side}`;
  return `${joint === "first" ? edge : inner} ${side} ${joint === "last" ? edge : inner}`;
};

/** A nixie plate is the tube itself: a glass dome over a flat socket. Every other plate takes its corner radius. */
/** Corners follow the concentric rule: a plate is either a full pill or rounded no more than twice its top padding, so
 *  what sits inside keeps an even margin to the edge and no corner lands halfway between a tile and a pill. */
const PILL = 50;
const radiusOf = (style: PieceStyle): string => {
  if (style.finish === "nixie") return "50% 50% 0.1em 0.1em / 0.9em 0.9em 0.1em 0.1em";
  if (style.radius >= PILL) return "999px";
  return `min(${vh(style.radius / 8)}, ${vh(style.size * 0.52)})`;
};
/** The radius of something drawn inside the plate: the plate's own less the side padding between them. */
const innerRadius = (style: PieceStyle, cap: string): string => (style.bg || style.finish ? `min(${cap}, max(0px, calc(${radiusOf(style)} - ${vh(style.size * 0.55)})))` : cap);

/** A skewed readout with a tag draws the label as a filled block in front of the value plate. */
const isTagged = (piece: HudPiece): boolean => !!(piece.style.skew && piece.style.tag && labelOf(piece));

function frame(piece: HudPiece, boxed: boolean, joint?: Joint): CSSProperties {
  const { style } = piece;
  const skew = style.skew ?? 0;
  return {
    fontFamily: FONT_FAMILY[style.font],
    fontSize: vh(style.size),
    fontWeight: FONT_WEIGHT[style.font],
    fontStyle: FONT_STYLE[style.font],
    lineHeight: 1,
    color: style.color,
    opacity: style.opacity,
    textShadow: style.shadow === "soft" && boxed && style.bg ? undefined : SHADOWS[style.shadow]?.(style.color),
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "0.34em",
    whiteSpace: "nowrap",
    fontVariantNumeric: "tabular-nums",
    ...(joint ? { padding: padOf(piece, joint) } : {}),
    ...(boxed && !joint && (style.bg || style.border || skew || style.finish || style.frame) ? {
      padding: isTagged(piece) ? 0 : padOf(piece),
      boxShadow: style.shadow === "soft" ? `0 ${vh(0.5)} ${vh(1.6)} rgba(0,0,0,0.3)` : undefined,
      ...plateLook(style),
      ...(skew ? { transform: `skewX(${skew}deg)`, position: "relative" } : { border: style.border && !style.frame && style.finish !== "lcd" && style.finish !== "tube" ? `${vh(0.12)} solid ${style.border}` : undefined }),
      borderRadius: skew ? 0 : radiusOf(style),
    } : {}),
  };
}

/** Labels and units: a clear step below the value, a touch of tracking so the small size stays open. */
const small: CSSProperties = { fontSize: "0.62em", opacity: 0.72, letterSpacing: "0.06em" };

function secondary(piece: HudPiece, unit = false): CSSProperties {
  const { accent, lower, labelAbove } = piece.style;
  // With the name set above, the accent marks the name; the unit belongs to the figure.
  const tinted = accent && !(unit && (isTagged(piece) || labelAbove));
  return { ...small, ...(tinted ? { color: accent, opacity: 1 } : {}), ...(lower ? { textTransform: "lowercase" } : {}) };
}

function labelOf(piece: HudPiece): string {
  if (!piece.metric || !piece.style.label) return "";
  return piece.text || LABELS[piece.metric];
}

/** Monospaced faces give the decimal mark and the degree sign a full cell; those two are set in a narrow one so "11,5" and "°C" read as one. */
const TIGHT = new Set(["b612"]);
const narrow = { display: "inline-block", width: "0.32em", textAlign: "center" } as const;

/**
 * Steam's stylesheet re-checks its `:root:has()` rules whenever a node is added or removed, about 10 ms a frame on a
 * Deck; a value that ticks is written into the text node it already has.
 */
export function setText(node: Node, text: string): void {
  const only = node.firstChild;
  if (only && only === node.lastChild && only.nodeType === Node.TEXT_NODE) {
    if ((only as Text).data !== text) (only as Text).data = text;
  } else if (node.textContent !== text) {
    node.textContent = text;
  }
}

function writeValue(node: HTMLElement, text: string, tight: boolean): void {
  const at = tight ? text.search(/[.,]/) : -1;
  if (at < 0) {
    setText(node, text);
    return;
  }
  const [before, mark, after] = node.childNodes;
  if (node.childNodes.length === 3 && before.nodeType === Node.TEXT_NODE && mark.nodeName === "SPAN" && after.nodeType === Node.TEXT_NODE) {
    setText(before, text.slice(0, at));
    setText(mark, text[at]);
    setText(after, text.slice(at + 1));
    return;
  }
  const narrowMark = node.ownerDocument.createElement("span");
  narrowMark.textContent = text[at];
  Object.assign(narrowMark.style, narrow);
  node.replaceChildren(text.slice(0, at), narrowMark, text.slice(at + 1));
}

/** Units, and with segments the labels too, set in the face's companion (see COMPANION). */
const faceOf = (font: FontId | undefined): CSSProperties => (font ? { fontFamily: FONT_FAMILY[font], fontWeight: FONT_WEIGHT[font], fontStyle: "normal" } : {});
const unitFace = (piece: HudPiece): CSSProperties => faceOf(COMPANION[piece.style.font]);
const labelFace = (piece: HudPiece): CSSProperties => (piece.style.font === "seg7" ? faceOf(COMPANION.seg7) : {});

const unitText = (unit: string, tight: boolean) => (tight && unit.startsWith("°") ? <><span style={narrow}>°</span>{unit.slice(1)}</> : unit);

const LiveUnit: FC<{ piece: HudPiece; source: LiveSource; locale: string }> = ({ piece, source, locale }) => {
  const node = useRef<HTMLSpanElement>(null);
  useLive(source, useCallback((snapshot: HudSnapshot | null) => {
    const value = valueOf(piece, snapshot);
    if (node.current) setText(node.current, value === null ? "" : textOf(piece, value, locale, snapshot).unit);
  }, [piece, locale]));
  return <span ref={node} />;
};

function displayUnit(piece: HudPiece, source: LiveSource, locale: string, tight = false) {
  if (!piece.metric || !piece.style.unit) return "";
  if (piece.metric === "playtime" || piece.metric === "battery_time") return <LiveUnit piece={piece} source={source} locale={locale} />;
  return unitText(formatValue(piece.metric, null, locale).unit, tight);
}

/**
 * Seven segments draw the decimal comma as a point and the dash as the middle bar. The unlit segments show through
 * as on a real panel: every lit figure sits over an "8" in the same place.
 */
const SEGMENT_TEXT = (text: string) => text.replace(",", ".").replace(DASH, "--");
const unlit = (text: string) => text.replace(/[0-9A-Za-z-]/g, "8");
const UNLIT_OPACITY = 0.1;

/** A caption over the value: small, tracked capitals, as printed on a panel. */
const caption: CSSProperties = { fontSize: "0.4em", letterSpacing: "0.16em", textTransform: "uppercase", lineHeight: 1 };

const Readout: FC<{ piece: HudPiece; source: LiveSource; locale: string; boxed: boolean; joint?: Joint }> = ({ piece, source, locale, boxed, joint }) => {
  const root = useRef<HTMLDivElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const ghost = useRef<HTMLSpanElement>(null);
  const segments = piece.style.font === "seg7";
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    const raw = textOf(piece, reading, locale, snapshot).text;
    const text = segments ? SEGMENT_TEXT(raw) : raw;
    if (value.current) writeValue(value.current, text, TIGHT.has(piece.style.font));
    if (ghost.current) setText(ghost.current, unlit(text));
    if (root.current) root.current.style.color = colorFor(piece.style, reading);
  }, [piece, locale, segments]);
  useLive(source, apply);
  const { style } = piece;
  const tight = TIGHT.has(style.font);
  const label = labelOf(piece);
  const unit = displayUnit(piece, source, locale, tight);
  const skew = style.skew ?? 0;
  const upright: CSSProperties = skew ? { display: "inline-block", transform: `skewX(${-skew}deg)` } : {};
  const tagged = isTagged(piece);
  const above = !!style.labelAbove && !!label && !tagged;
  const initial = piece.kind === "text" ? piece.text : segments ? SEGMENT_TEXT(DASH) : DASH;
  const figure = segments
    ? (
      <span style={{ ...upright, position: "relative", display: "inline-block" }}>
        <span ref={ghost} aria-hidden data-unlit style={{ position: "absolute", left: 0, top: 0, opacity: UNLIT_OPACITY, textShadow: "none" }}>{unlit(initial ?? "")}</span>
        <span ref={value} data-value style={{ position: "relative" }}>{initial}</span>
      </span>
    )
    : <span style={upright}><span ref={value} data-value>{initial}</span></span>;
  const reading = (
    <span style={{ display: "inline-flex", alignItems: "baseline", gap: "0.2em", ...(tagged ? { flex: 1, justifyContent: "flex-end", padding: padOf(piece) } : {}) }}>
      {figure}
      {unit && <span style={{ ...secondary(piece, true), ...unitFace(piece), ...upright }}>{unit}</span>}
    </span>
  );
  const name = label && (tagged
    ? <span style={{ background: style.tag, padding: padOf(piece), minWidth: "3.4ch", alignSelf: "stretch", display: "inline-flex", alignItems: "center" }}><span style={{ ...secondary(piece), ...labelFace(piece), fontSize: "0.8em", opacity: 1, ...upright }}>{label}</span></span>
    : <span style={{ ...secondary(piece), ...labelFace(piece), ...(above ? caption : {}), ...upright }}>{label}</span>);
  // Name and figure share a baseline inside a line that sits in the middle of the plate, however tall the row makes it.
  const line = !tagged && !above;
  return (
    <div ref={root} className="pdc-hud-piece" data-piece={piece.id}
      style={{ ...frame(piece, boxed, joint), alignItems: tagged ? "center" : above ? "flex-start" : "baseline", ...(above ? { flexDirection: "column", justifyContent: "center", gap: "0.16em" } : {}), ...(line ? { alignItems: "center" } : {}) }}>
      {skew !== 0 && style.border && <span style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: BAR, background: style.border }} />}
      {line
        ? <span style={{ display: "flex", flex: 1, alignItems: "baseline", justifyContent: "space-between", gap: "0.34em" }}>{name}{reading}</span>
        : <>{name}{reading}</>}
    </div>
  );
};

/** A 270 degree sweep, opening at the bottom: the opening holds the label and keeps the ring in the same language as the gauge and the dial. */
const SWEEP_START = 135;
const SWEEP = 270;

function arcPath(cx: number, cy: number, radius: number, from: number, sweep: number): string {
  const point = (angle: number) => {
    const radians = (angle * Math.PI) / 180;
    return `${(cx + radius * Math.cos(radians)).toFixed(2)} ${(cy + radius * Math.sin(radians)).toFixed(2)}`;
  };
  return `M${point(from)} A${radius} ${radius} 0 ${sweep > 180 ? 1 : 0} 1 ${point(from + sweep)}`;
}

/** What sits under a track so it reads over a bright frame; the track itself is the accent (the piece color without one) at low opacity. */
const UNDERLAY = "rgba(0,0,0,0.38)";
const TRACK_OPACITY = 0.24;

const RING_PATH = arcPath(20, 20, 15, SWEEP_START, SWEEP);

const Ring: FC<{ piece: HudPiece; source: LiveSource; locale: string }> = ({ piece, source, locale }) => {
  const arc = useRef<SVGPathElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    if (arc.current) {
      arc.current.setAttribute("stroke-dasharray", `${(fraction(piece.metric!, reading) * 100).toFixed(1)} 100`);
      arc.current.setAttribute("stroke", colorFor(piece.style, reading));
      arc.current.style.visibility = reading === null ? "hidden" : "visible";
    }
    if (value.current) setText(value.current, textOf(piece, reading, locale, snapshot).text);
  }, [piece, locale]);
  useLive(source, apply);
  const unit = displayUnit(piece, source, locale);
  const label = piece.style.label ? labelOf(piece) || LABELS[piece.metric!] : "";
  return (
    <div className="pdc-hud-piece" data-piece={piece.id} style={{ ...frame(piece, true), color: piece.style.accent ?? "#ffffff", position: "relative", justifyContent: "center", ...(piece.style.bg || piece.style.finish ? { padding: vh(piece.style.size * 0.3), ...(piece.style.radius > 0 ? { borderRadius: "50%", alignSelf: "center" } : {}) } : {}) }}>
      <span style={{ position: "relative", display: "block", width: "3.4em", height: "3.4em" }}>
        <svg viewBox="0 0 40 40" style={{ position: "absolute", inset: 0, width: "100%", height: "100%", display: "block", overflow: "visible" }}>
          <path d={RING_PATH} fill="none" stroke={UNDERLAY} strokeWidth="5.4" strokeLinecap="round" />
          <path d={RING_PATH} fill="none" stroke={piece.style.accent ?? piece.style.color} strokeOpacity={TRACK_OPACITY} strokeWidth="3.6" strokeLinecap="round" />
          <path ref={arc} d={RING_PATH} pathLength={100} fill="none" stroke={piece.style.color} strokeWidth="3.6" strokeLinecap="round" strokeDasharray="0 100" style={{ visibility: "hidden" }} />
        </svg>
        <span style={{ position: "absolute", left: 0, right: 0, top: label ? "47%" : "50%", transform: "translateY(-50%)", display: "grid", gridTemplateColumns: "1fr auto 1fr", alignItems: "baseline", justifyItems: "start" }}>
          <span />
          <span ref={value} data-value style={{ fontSize: "0.8em" }}>{DASH}</span>
          {unit && <span style={{ ...small, ...unitFace(piece), fontSize: "0.5em", marginLeft: "0.14em" }}>{unit}</span>}
        </span>
        {label && <span style={{ ...small, position: "absolute", left: 0, right: 0, bottom: "5%", textAlign: "center", fontSize: "0.5em" }}>{label}</span>}
      </span>
    </div>
  );
};

const SEGMENTS = "repeating-linear-gradient(90deg, #000 0, #000 calc(10% - 0.14em), transparent calc(10% - 0.14em), transparent 10%)";

const Bar: FC<{ piece: HudPiece; source: LiveSource; locale: string; joint?: Joint }> = ({ piece, source, locale, joint }) => {
  const fill = useRef<HTMLSpanElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    if (fill.current) {
      const percent = fraction(piece.metric!, reading) * 100;
      fill.current.style.width = percent > 0 ? `max(${percent.toFixed(1)}%, 0.42em)` : "0";
      fill.current.style.background = colorFor(piece.style, reading);
    }
    if (value.current) setText(value.current, textOf(piece, reading, locale, snapshot).text);
  }, [piece, locale]);
  useLive(source, apply);
  const unit = displayUnit(piece, source, locale);
  const segmented = piece.style.grid === "graticule";
  const mask: CSSProperties = segmented ? { WebkitMaskImage: SEGMENTS, maskImage: SEGMENTS } : {};
  return (
    <div className="pdc-hud-piece" data-piece={piece.id} style={{ ...frame(piece, true, joint), color: piece.style.accent ?? "#ffffff", flexDirection: "column", alignItems: "stretch", justifyContent: "center", gap: "0.3em" }}>
      <span style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "1em" }}>
        {piece.style.label && <span style={{ ...small, flexShrink: 0, letterSpacing: "0.1em" }}>{LABELS[piece.metric!]}</span>}
        <span style={{ display: "inline-flex", alignItems: "baseline", gap: "0.14em", marginLeft: "auto" }}>
          <span ref={value} data-value style={{ fontSize: "0.92em" }}>{DASH}</span>
          {unit && <span style={{ ...small, ...unitFace(piece) }}>{unit}</span>}
        </span>
      </span>
      <span style={{ position: "relative", display: "block", width: "100%", minWidth: "7em", height: "0.4em", borderRadius: innerRadius(piece.style, "0.2em"), overflow: "hidden", background: UNDERLAY, ...mask }}>
        <span style={{ position: "absolute", inset: 0, background: piece.style.accent ?? piece.style.color, opacity: TRACK_OPACITY }} />
        <span ref={fill} data-fill style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: "0", borderRadius: innerRadius(piece.style, "0.2em"), background: piece.style.color }} />
      </span>
    </div>
  );
};

function seriesOf(piece: HudPiece, snapshot: HudSnapshot, history: number[]): number[] {
  if (piece.metric === "frametime") return snapshot.series.frametime;
  if (piece.metric === "fps") return snapshot.series.fps;
  return history;
}

/** Adds the snapshot's reading to the history a non-series metric draws; redrawing must not call this. */
function record(piece: HudPiece, snapshot: HudSnapshot, history: number[]): void {
  if (piece.metric === "frametime" || piece.metric === "fps") return;
  const reading = valueOf(piece, snapshot);
  if (reading === null) return;
  history.push(reading);
  if (history.length > HISTORY) history.shift();
}

const Graph: FC<{ piece: HudPiece; source: LiveSource; locale: string; joint?: Joint }> = ({ piece, source, locale, joint }) => {
  const canvas = useRef<HTMLCanvasElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const history = useRef<number[]>([]);
  const last = useRef<HudSnapshot | null>(null);
  const size = useRef({ width: 1, height: 1, ratio: 1, fontPx: 8 });
  const graticule = piece.style.grid === "graticule";

  const draw = useCallback(() => {
    const node = canvas.current;
    if (!node) return;
    const { width, height, ratio, fontPx } = size.current;
    if (node.width !== width || node.height !== height) {
      node.width = width;
      node.height = height;
    }
    const context = node.getContext("2d");
    if (!context) return;
    const snapshot = last.current;
    const points = snapshot ? seriesOf(piece, snapshot, history.current) : [];
    drawGraph(context, width, height, points, {
      color: colorFor(piece.style, valueOf(piece, snapshot)),
      base: piece.style.color,
      font: FONT_FAMILY[piece.style.font],
      ratio,
      fontPx,
      graticule,
      refs: refsOf(piece.metric),
      bottom: isFrameMargin(piece.metric) ? Math.min(rangeOf(piece.metric!)[0], ...points) : 0,
      top: points.length ? graphTop(piece.metric!, points) : 1,
    });
  }, [piece, graticule]);

  // Measured on resize, not per snapshot: reading the size forces a layout in Steam's window.
  useLayoutEffect(() => {
    const node = canvas.current;
    if (!node) return;
    const measure = () => {
      const ratio = node.ownerDocument.defaultView?.devicePixelRatio ?? 1;
      const em = parseFloat(node.ownerDocument.defaultView?.getComputedStyle(node).fontSize ?? "") || 16;
      size.current = { width: Math.max(1, Math.round(node.clientWidth * ratio)), height: Math.max(1, Math.round(node.clientHeight * ratio)), ratio, fontPx: Math.max(7 * ratio, Math.round(em * 0.4 * ratio)) };
      draw();
    };
    measure();
    // The plugin runs in SharedJSContext; an observer from that window never reports on Steam's window.
    const Observer = node.ownerDocument.defaultView?.ResizeObserver ?? ResizeObserver;
    const observer = new Observer(measure);
    observer.observe(node);
    return () => observer.disconnect();
  }, [draw]);

  useEffect(() => {
    history.current = [];
  }, [piece.metric]);

  const apply = useCallback((snapshot: HudSnapshot | null) => {
    if (snapshot && last.current && snapshot.appid !== last.current.appid) history.current = [];
    last.current = snapshot;
    if (snapshot) record(piece, snapshot, history.current);
    if (value.current) setText(value.current, textOf(piece, valueOf(piece, snapshot), locale, snapshot).text);
    draw();
  }, [piece, locale, draw]);
  useLive(source, apply);
  return (
    <div className="pdc-hud-piece" data-piece={piece.id} style={frame(piece, true, joint)}>
      {labelOf(piece) && <span style={secondary(piece)}>{labelOf(piece)}</span>}
      <canvas ref={canvas} style={graticule ? { width: "8em", height: "6.4em", display: "block" } : { width: "7em", height: "2.2em", display: "block" }} />
      {piece.style.unit && <span style={{ display: "inline-flex", alignItems: "baseline", gap: "0.14em", fontSize: "0.8em" }}><span ref={value} data-value>{DASH}</span><span style={{ ...small, ...unitFace(piece) }}>{displayUnit(piece, source, locale)}</span></span>}
    </div>
  );
};

/** The semicircle shares the dial's language in a lighter build: a graduated scale over a track that fills, and a
 *  pointer riding the end of the fill. */
const GAUGE_PATH = arcPath(60, 60, 48, 180, 180);
const GAUGE_TICKS = Array.from({ length: 21 }, (_, index) => {
  const major = index % 5 === 0;
  const angle = ((180 + index * 9) * Math.PI) / 180;
  const inner = major ? 33 : 36.5;
  return { key: index, major, x0: 60 + 39.5 * Math.cos(angle), y0: 60 + 39.5 * Math.sin(angle), x1: 60 + inner * Math.cos(angle), y1: 60 + inner * Math.sin(angle) };
});

const Gauge: FC<{ piece: HudPiece; source: LiveSource; locale: string; joint?: Joint }> = ({ piece, source, locale, joint }) => {
  const arc = useRef<SVGPathElement>(null);
  const pointer = useRef<SVGGElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    const share = fraction(piece.metric!, reading);
    const color = colorFor(piece.style, reading);
    if (arc.current) {
      arc.current.setAttribute("stroke-dasharray", `${(share * 100).toFixed(1)} 100`);
      arc.current.setAttribute("stroke", color);
      arc.current.style.visibility = reading === null ? "hidden" : "visible";
    }
    if (pointer.current) {
      pointer.current.setAttribute("transform", `rotate(${(180 * share).toFixed(1)} 60 60)`);
      pointer.current.setAttribute("fill", color);
      pointer.current.style.visibility = reading === null ? "hidden" : "visible";
    }
    if (value.current) setText(value.current, textOf(piece, reading, locale, snapshot).text);
  }, [piece, locale]);
  useLive(source, apply);
  const unit = displayUnit(piece, source, locale);
  const tick = piece.style.accent ?? "#ffffff";
  return (
    <div className="pdc-hud-piece" data-piece={piece.id} style={{ ...frame(piece, true, joint), color: tick, position: "relative", display: "inline-block" }}>
      <svg viewBox="0 0 120 66" style={{ width: "5em", height: "2.75em", display: "block", overflow: "visible" }}>
        <path d={GAUGE_PATH} fill="none" stroke={UNDERLAY} strokeWidth="9" strokeLinecap="butt" />
        <path d={GAUGE_PATH} fill="none" stroke={piece.style.accent ?? piece.style.color} strokeOpacity={TRACK_OPACITY} strokeWidth="5.5" strokeLinecap="butt" />
        <path ref={arc} d={GAUGE_PATH} pathLength={100} fill="none" stroke={piece.style.color} strokeWidth="5.5" strokeLinecap="butt" strokeDasharray="0 100" style={{ visibility: "hidden" }} />
        {GAUGE_TICKS.map((mark) => <line key={mark.key} x1={mark.x0.toFixed(2)} y1={mark.y0.toFixed(2)} x2={mark.x1.toFixed(2)} y2={mark.y1.toFixed(2)} stroke={tick} strokeOpacity={mark.major ? 0.85 : 0.45} strokeWidth={mark.major ? 1.8 : 0.9} />)}
        <g ref={pointer} data-pointer style={{ visibility: "hidden" }}>
          <path d="M5 60 L17 56.6 L17 63.4 Z" stroke="rgba(0,0,0,0.45)" strokeWidth="0.8" strokeLinejoin="round" />
        </g>
      </svg>
      <span style={{ position: "absolute", left: 0, right: 0, bottom: "0.04em", display: "grid", gridTemplateColumns: "1fr auto 1fr", alignItems: "baseline", justifyItems: "start" }}>
        <span />
        <span ref={value} data-value style={{ fontSize: "1.05em" }}>{DASH}</span>
        {unit && <span style={{ ...small, ...unitFace(piece), fontSize: "0.5em", marginLeft: "0.14em" }}>{unit}</span>}
      </span>
    </div>
  );
};

const BLOCKS = 10;

const Blocks: FC<{ piece: HudPiece; source: LiveSource; locale: string; joint?: Joint }> = ({ piece, source, locale, joint }) => {
  const root = useRef<HTMLDivElement>(null);
  const cells = useRef<Array<HTMLSpanElement | null>>([]);
  const value = useRef<HTMLSpanElement>(null);
  const filled = useRef(-1);
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    const count = Math.round(fraction(piece.metric!, reading) * BLOCKS);
    if (count !== filled.current) {
      filled.current = count;
      cells.current.forEach((cell, index) => {
        if (cell) cell.style.background = index < count ? "currentColor" : "transparent";
      });
    }
    if (value.current) setText(value.current, textOf(piece, reading, locale, snapshot).text);
    if (root.current) root.current.style.color = colorFor(piece.style, reading);
  }, [piece, locale]);
  useLive(source, apply);
  const label = labelOf(piece);
  const unit = displayUnit(piece, source, locale);
  return (
    <div ref={root} className="pdc-hud-piece" data-piece={piece.id} style={frame(piece, true, joint)}>
      {label && <span style={secondary(piece)}>{label}</span>}
      <span style={{ display: "inline-flex", gap: "0.1em", alignItems: "center" }}>
        {Array.from({ length: BLOCKS }, (_, index) => (
          <span key={index} ref={(node) => { cells.current[index] = node; }} data-block style={{ width: "0.42em", height: "0.7em", boxSizing: "border-box", border: "0.07em solid currentColor", background: "transparent" }} />
        ))}
      </span>
      <span style={{ display: "inline-flex", gap: "0.3em", alignItems: "center", minWidth: "3.6ch", justifyContent: "flex-end" }}>
        <span ref={value} data-value>{DASH}</span>
        {unit && <span style={{ ...secondary(piece), ...unitFace(piece) }}>{unit}</span>}
      </span>
    </div>
  );
};

/** The speed tape of a flight display: ticks every 10 FPS slide behind a fixed pointer that reads the value. */
const TAPE_MAX = 240;
const TAPE_STEP = 10;
const TAPE_EM = 0.16;
const TAPE_HEIGHT = 10;
const TAPE_STRIP = 3.6;
const TAPE_WIDTH = 6.3;
const NOTCH = "0.8em";
const NUMERAL_MARGIN = 0.9;

const Tape: FC<{ piece: HudPiece; source: LiveSource; locale: string }> = ({ piece, source, locale }) => {
  const minimum = isFrameMargin(piece.metric) ? -TAPE_MAX : 0;
  const layers = useRef<Array<HTMLDivElement | null>>([]);
  const numerals = useRef<Array<HTMLDivElement | null>>([]);
  const value = useRef<HTMLSpanElement>(null);
  const pointer = useRef<HTMLDivElement>(null);
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    const at = reading === null ? 0 : Math.min(TAPE_MAX, Math.max(minimum, reading));
    const shift = `translateY(${(TAPE_HEIGHT / 2 - (TAPE_MAX - at) * TAPE_EM).toFixed(2)}em)`;
    for (const layer of layers.current) {
      if (layer) {
        layer.style.transform = shift;
        layer.style.opacity = reading === null ? "0" : "1";
      }
    }
    // Numerals only show while they sit wholly inside the strip, so none is ever cut off.
    numerals.current.forEach((node, index) => {
      if (node) node.style.visibility = Math.abs(minimum + index * 2 * TAPE_STEP - at) * TAPE_EM <= TAPE_HEIGHT / 2 - NUMERAL_MARGIN ? "visible" : "hidden";
    });
    if (value.current) setText(value.current, textOf(piece, reading, locale, snapshot).text);
    if (pointer.current) pointer.current.style.color = colorFor(piece.style, reading);
  }, [piece, locale]);
  useLive(source, apply);
  const { style } = piece;
  const ticks = Array.from({ length: (TAPE_MAX - minimum) / TAPE_STEP + 1 }, (_, index) => minimum + index * TAPE_STEP);
  const majors = ticks.filter((tick) => tick % (2 * TAPE_STEP) === 0);
  const top = (tick: number) => `${((TAPE_MAX - tick) * TAPE_EM).toFixed(2)}em`;
  const layer = (): CSSProperties => ({ position: "absolute", left: 0, top: 0, width: "100%", height: `${(TAPE_MAX - minimum) * TAPE_EM}em`, willChange: "transform" });
  const hairline = vh(0.12);
  const cut = `polygon(0 50%, ${NOTCH} 0, 100% 0, 100% 100%, ${NOTCH} 100%)`;
  const fill = style.bg ? `linear-gradient(${style.bg}, ${style.bg}), black` : "black";
  return (
    <div className="pdc-hud-piece" data-piece={piece.id} style={{ ...frame(piece, false), display: "block", position: "relative", width: `${TAPE_WIDTH}em`, height: `${TAPE_HEIGHT}em` }}>
      <div style={{ position: "absolute", left: 0, top: 0, width: `${TAPE_STRIP}em`, height: "100%", overflow: "hidden", background: style.bg, border: style.border ? `${hairline} solid ${style.border}` : undefined, boxSizing: "border-box" }}>
        <div style={{ position: "absolute", inset: 0, WebkitMaskImage: "linear-gradient(to bottom, transparent, black 20%, black 80%, transparent)" }}>
          <div ref={(node) => { layers.current[0] = node; }} style={layer()}>
            {ticks.map((tick) => (
              <span key={tick} style={{ position: "absolute", left: "0.2em", top: top(tick), width: tick % (2 * TAPE_STEP) === 0 ? "0.8em" : "0.45em", height: vh(0.14), background: style.color }} />
            ))}
          </div>
        </div>
        <div ref={(node) => { layers.current[1] = node; }} style={layer()}>
          {majors.map((tick, index) => (
            <div key={tick} ref={(node) => { numerals.current[index] = node; }} style={{ position: "absolute", left: "1.3em", top: top(tick) }}>
              <span data-tick style={{ display: "block", transform: "translateY(-50%)", fontSize: "0.85em", lineHeight: 1, color: style.accent ?? style.color }}>{tick}</span>
            </div>
          ))}
        </div>
      </div>
      <div ref={pointer} style={{ position: "absolute", left: `${TAPE_STRIP - 1.2}em`, top: `${TAPE_HEIGHT / 2}em`, transform: "translateY(-50%)", width: `${TAPE_WIDTH - TAPE_STRIP + 1.2}em`, height: "2.1em", background: style.color, clipPath: cut }}>
        <div style={{ position: "absolute", inset: hairline, background: fill, clipPath: cut, display: "flex", alignItems: "center", justifyContent: "flex-end", padding: "0 0.6em" }}>
          <span ref={value} data-value style={{ fontSize: "1.15em" }}>{DASH}</span>
        </div>
      </div>
    </div>
  );
};

/** A round dial: the needle sweeps 270 degrees from bottom left to bottom right, and the scale takes the colors of the rule, so a red zone sits where the rule says. */
const DIAL_START = 135;
const DIAL_SWEEP = 270;
const polar = (angle: number, radius: number): [number, number] => {
  const radians = (angle * Math.PI) / 180;
  return [50 + radius * Math.cos(radians), 50 + radius * Math.sin(radians)];
};
const fixed = (n: number) => n.toFixed(2);

/** Relative luminance of a hex color, alpha ignored; unknown colors count as dark. */
function lightness(color: string | undefined): number {
  const hex = color?.match(/^#([0-9a-f]{6})/i)?.[1];
  if (!hex) return 0;
  const [r, g, b] = [0, 2, 4].map((at) => parseInt(hex.slice(at, at + 2), 16) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Blends two hex colors, alpha ignored. */
function mix(color: string, other: string, amount: number): string {
  const channel = (hex: string, at: number) => parseInt(hex.slice(at, at + 2), 16);
  return `#${[1, 3, 5].map((at) => Math.round(channel(color, at) * (1 - amount) + channel(other, at) * amount).toString(16).padStart(2, "0")).join("")}`;
}

/** Numbered marks fall on round values: the smallest step that keeps the scale to a few intervals. */
function scaleStep(low: number, high: number, intervals: number): number {
  return [5, 10, 20, 25, 50, 100, 200, 500, 1000].find((step) => (high - low) / step <= intervals) ?? (high - low) / intervals;
}

/** A tapered needle along +x from the hub, with a short counterweight behind it. */
const NEEDLE = "M-9 -2.4 L-2 -1.9 L30 -1.05 L40.5 0 L30 1.05 L-2 1.9 L-9 2.4 Z";

/** The instrument is static gradients over a few paths: a turned bezel, a face that darkens to its rim, a band where
 *  the rule changes color, a graduated scale, a tapered needle with its shadow, a flat hub cap and a sheen of glass.
 *  Only the needle and the value move. */
const Dial: FC<{ piece: HudPiece; source: LiveSource; locale: string }> = ({ piece, source, locale }) => {
  const needle = useRef<SVGGElement>(null);
  const shadow = useRef<SVGGElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const id = useId().replace(/:/g, "");
  const metric = piece.metric!;
  const [low, high] = rangeOf(metric);
  const { style } = piece;
  const face = style.bg ?? "#0b0c0e";
  const light = lightness(face) > 0.45;
  const numerals = style.accent ?? (light ? "#16181a" : "#f1efe9");
  const angleOf = (reading: number) => DIAL_START + DIAL_SWEEP * Math.min(1, Math.max(0, (reading - low) / (high - low)));
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    const turn = `rotate(${reading === null ? DIAL_START : angleOf(reading)} 50 50)`;
    for (const node of [needle.current, shadow.current]) {
      if (!node) continue;
      node.setAttribute("transform", turn);
      node.style.visibility = reading === null ? "hidden" : "visible";
    }
    if (value.current) {
      setText(value.current, textOf(piece, reading, locale, snapshot).text);
      value.current.style.color = reading === null ? numerals : colorFor(style, reading);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [piece, locale]);
  useLive(source, apply);
  // The dial names what it reads under the hub, where the needle never sweeps: its label, or the unit when the metric has no label (FPS).
  const unit = displayUnit(piece, source, locale);
  const label = labelOf(piece);
  const caption = label && unit ? <>{label} {unit}</> : label || unit;
  const stops = style.colorRule?.stops ?? [];
  const zones = stops.map((stop, index, all) => ({
    from: Math.max(low, Math.min(high, index === 0 ? low : stop.at)),
    to: Math.max(low, Math.min(high, all[index + 1]?.at ?? high)),
    color: stop.color,
  })).filter((zone) => zone.to > zone.from);
  // The widest zone is the normal range and stays in the print color; the others are warnings and get a band.
  const normal = zones.reduce<(typeof zones)[number] | undefined>((wide, zone) => (!wide || zone.to - zone.from > wide.to - wide.from ? zone : wide), undefined);
  const warnings = zones.filter((zone) => zone !== normal);
  const inkAt = (reading: number) => warnings.find((zone) => reading >= zone.from && reading <= zone.to)?.color ?? numerals;
  const step = scaleStep(low, high, style.size < 2.6 ? 4 : 6);
  const first = Math.ceil(low / step) * step;
  const majors = Array.from({ length: Math.floor((high - first) / step) + 1 }, (_, index) => first + index * step);
  const minors = Array.from({ length: Math.round((high - low) / (step / 5)) + 1 }, (_, index) => low + (index * step) / 5).filter((mark) => !majors.some((major) => Math.abs(major - mark) < 1e-6));
  const band = (zone: { from: number; to: number }, radius: number) => {
    const [x0, y0] = polar(angleOf(zone.from), radius);
    const [x1, y1] = polar(angleOf(zone.to), radius);
    return `M${fixed(x0)} ${fixed(y0)} A${radius} ${radius} 0 ${angleOf(zone.to) - angleOf(zone.from) > 180 ? 1 : 0} 1 ${fixed(x1)} ${fixed(y1)}`;
  };
  // A tag color turns the bezel into that metal (brass, copper); without one it is chrome, bright on a light face.
  const bezel = style.tag ? [mix(style.tag, "#ffffff", 0.55), style.tag, mix(style.tag, "#000000", 0.55)] : light ? ["#fbfcfd", "#9aa1a8", "#5f656c"] : ["#8a8f96", "#2a2d31", "#121315"];
  return (
    <div className="pdc-hud-piece" data-piece={piece.id} style={{ ...frame(piece, false), display: "block", position: "relative", width: "7em", height: "7em" }}>
      <svg viewBox="0 0 100 100" style={{ width: "100%", height: "100%", display: "block", overflow: "visible" }}>
        <defs>
          <linearGradient id={`${id}b`} x1="0" y1="0" x2="0.35" y2="1">
            <stop offset="0" stopColor={bezel[0]} />
            <stop offset="0.55" stopColor={bezel[1]} />
            <stop offset="1" stopColor={bezel[2]} />
          </linearGradient>
          <radialGradient id={`${id}f`} cx="0.5" cy="0.42" r="0.6">
            <stop offset="0" stopColor="#ffffff" stopOpacity={light ? 0.28 : 0.07} />
            <stop offset="0.7" stopColor="#000000" stopOpacity="0" />
            <stop offset="1" stopColor="#000000" stopOpacity={light ? 0.28 : 0.55} />
          </radialGradient>
          <linearGradient id={`${id}g`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#ffffff" stopOpacity={light ? 0.4 : 0.13} />
            <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
          </linearGradient>
        </defs>
        <circle cx="50" cy="50" r="50" fill="rgba(0,0,0,0.35)" />
        <circle cx="50" cy="50" r="49" fill={`url(#${id}b)`} />
        <circle cx="50" cy="50" r="45.6" fill={face} />
        <circle cx="50" cy="50" r="45.6" fill={`url(#${id}f)`} stroke={style.border ?? "rgba(0,0,0,0.6)"} strokeWidth="0.8" />
        <path d={band({ from: low, to: high }, 43)} fill="none" stroke={numerals} strokeOpacity="0.3" strokeWidth="0.6" />
        {warnings.map((zone, index) => <path key={index} data-zone d={band(zone, 41.6)} fill="none" stroke={zone.color} strokeWidth="3.4" />)}
        {minors.map((mark) => {
          const [x0, y0] = polar(angleOf(mark), 43);
          const [x1, y1] = polar(angleOf(mark), 40);
          return <line key={`m${mark}`} x1={fixed(x0)} y1={fixed(y0)} x2={fixed(x1)} y2={fixed(y1)} stroke={inkAt(mark)} strokeOpacity="0.75" strokeWidth="0.7" />;
        })}
        {majors.map((mark) => {
          const [x0, y0] = polar(angleOf(mark), 43);
          const [x1, y1] = polar(angleOf(mark), 36.5);
          return <line key={`M${mark}`} x1={fixed(x0)} y1={fixed(y0)} x2={fixed(x1)} y2={fixed(y1)} stroke={inkAt(mark)} strokeWidth="1.7" />;
        })}
        {majors.map((mark) => {
          const [x, y] = polar(angleOf(mark), 27.5);
          return <text key={`t${mark}`} data-tick x={fixed(x)} y={fixed(y)} fill={inkAt(mark)} fontSize="7.5" textAnchor="middle" dominantBaseline="central">{Math.round(mark)}</text>;
        })}
        <g transform="translate(1.1 1.8)">
          <g ref={shadow} transform={`rotate(${DIAL_START} 50 50)`} style={{ visibility: "hidden" }}>
            <path d={NEEDLE} transform="translate(50 50)" fill="#000000" fillOpacity="0.4" />
          </g>
        </g>
        <g ref={needle} data-needle transform={`rotate(${DIAL_START} 50 50)`} style={{ visibility: "hidden" }}>
          <path d={NEEDLE} transform="translate(50 50)" fill={style.color} />
          <path d="M-2 -0.5 L30 -0.3 L40.5 0 Z" transform="translate(50 50)" fill="#ffffff" fillOpacity="0.35" />
        </g>
        <circle cx="50" cy="50" r="4.4" fill="#141518" stroke={light ? "rgba(0,0,0,0.4)" : "rgba(255,255,255,0.22)"} strokeWidth="0.45" />
        <path d="M6 46 A44 44 0 0 1 94 46 Q50 30 6 46 Z" fill={`url(#${id}g)`} />
      </svg>
      {caption && <span data-caption style={{ ...small, ...unitFace(piece), position: "absolute", left: 0, right: 0, top: "61%", textAlign: "center", fontSize: "0.4em", letterSpacing: "0.14em", color: numerals, opacity: 0.85, transform: "translateY(-50%)" }}>{caption}</span>}
      <span style={{ position: "absolute", left: "37%", right: "37%", top: "68%", height: "14%", borderRadius: "0.12em", background: light ? "rgba(0,0,0,0.08)" : "rgba(0,0,0,0.5)", boxShadow: `inset 0 0.03em 0.08em rgba(0,0,0,${light ? 0.35 : 0.8}), 0 0.02em 0 rgba(255,255,255,${light ? 0.5 : 0.08})`, display: "flex", alignItems: "center", justifyContent: "center" }}>
        <span ref={value} data-value style={{ fontSize: "0.66em", color: numerals }}>{DASH}</span>
      </span>
    </div>
  );
};

function batteryStatusText(battery: HudSnapshot["batteryDetail"], locale: string): string {
  const labels = HUD_V2_STRINGS[locale as keyof typeof HUD_V2_STRINGS] ?? HUD_V2_STRINGS.en;
  switch (battery?.status) {
    case "Charging": return `⚡ ${labels["hud2.battery.charging"]}`;
    case "Full": return `✓ ${labels["hud2.battery.full"]}`;
    case "Not charging": return labels["hud2.battery.idle"];
    case "Discharging": {
      if (battery.seconds == null) return DASH;
      const { text, unit } = formatValue("battery_time", battery.seconds, locale);
      return `${text} ${unit}`;
    }
    default: return DASH;
  }
}

const CompactBattery: FC<{ piece: HudPiece; source: LiveSource; locale: string; joint?: Joint }> = ({ piece, source, locale, joint }) => {
  const value = useRef<HTMLSpanElement>(null);
  const detail = useRef<HTMLSpanElement>(null);
  const root = useRef<HTMLDivElement>(null);
  useLive(source, useCallback((snapshot: HudSnapshot | null) => {
    const percent = valueOf(piece, snapshot);
    const battery = snapshot?.batteryDetail;
    if (root.current) {
      root.current.style.color = colorFor(piece.style, percent);
      root.current.style.setProperty("--pdc-battery-fill", String(fraction("battery", percent)));
    }
    if (value.current) setText(value.current, percent == null ? DASH : `${percent}${piece.style.unit ? " %" : ""}`);
    if (detail.current) setText(detail.current, batteryStatusText(battery, locale));
  }, [piece, locale]));
  return (
    <div ref={root} className="pdc-hud-piece" data-piece={piece.id} style={{ ...frame(piece, piece.shape === "pill", joint), gap: "0.5em" }}>
      {labelOf(piece) && <span style={secondary(piece)}>{labelOf(piece)}</span>}
      <span style={{ position: "relative", minWidth: "3.7ch", padding: "0.12em 0.4em 0.12em 0.2em", textAlign: "center" }}>
        <BatteryGlyph color="currentColor" outline="currentColor" fillOpacity={0.2} style={{ strokeWidth: 3, position: "absolute", inset: 0, width: "100%", height: "100%" }} />
        <span ref={value} data-value style={{ position: "relative" }}>{DASH}</span>
      </span>
      <span ref={detail} style={unitFace(piece)}>{DASH}</span>
    </div>
  );
};

export const PieceView: FC<{ piece: HudPiece; source: LiveSource; locale: string; joint?: Joint }> = ({ piece, source, locale, joint }) => {
  const metric = piece.kind === "metric";
  if (piece.metric === "battery_compact" && (piece.shape === "pill" || piece.shape === "text")) {
    return <CompactBattery piece={piece} source={source} locale={locale} joint={joint} />;
  }
  switch (piece.shape) {
    case "ring": return <Ring piece={piece} source={source} locale={locale} />;
    case "bar": return <Bar piece={piece} source={source} locale={locale} joint={joint} />;
    case "graph": return <Graph piece={piece} source={source} locale={locale} joint={joint} />;
    case "gauge": return <Gauge piece={piece} source={source} locale={locale} joint={joint} />;
    case "blocks": return metric ? <Blocks piece={piece} source={source} locale={locale} joint={joint} /> : null;
    case "tape": return metric ? <Tape piece={piece} source={source} locale={locale} /> : null;
    case "dial": return metric ? <Dial piece={piece} source={source} locale={locale} /> : null;
    default: return <Readout piece={piece} source={source} locale={locale} boxed={piece.shape === "pill"} joint={joint} />;
  }
};

const SHIFT: Record<PieceGroup["anchor"], string> = {
  tl: "none", tr: "translateX(-100%)", bl: "translateY(-100%)", br: "translate(-100%, -100%)",
  tc: "translateX(-50%)", bc: "translate(-50%, -100%)",
};

const jointOf = (group: PieceGroup, index: number): Joint | undefined => {
  if (group.flow !== "column" || group.gap > 0 || group.pieces.length < 2) return undefined;
  return index === 0 ? "first" : index === group.pieces.length - 1 ? "last" : "middle";
};

/** The plate of a joined column: the first piece's background, border and corners, drawn once behind every row. */
function plateOf(group: PieceGroup): CSSProperties {
  if (!jointOf(group, 0)) return {};
  const first = group.pieces[0].style;
  return { ...plateLook(first), border: first.border && !first.frame && first.finish !== "lcd" && first.finish !== "tube" ? `${vh(0.12)} solid ${first.border}` : undefined, borderRadius: radiusOf(first) };
}

const SCRIM_PAD = { side: 2.4, bottom: 3.4 };

/** Sits behind the group and reaches up to the top edge of the screen, fading to nothing downward and at both ends, so the text needs no outline of its own. */
const Scrim: FC<{ y: number }> = ({ y }) => (
  <div
    aria-hidden
    data-scrim
    style={{
      position: "absolute",
      zIndex: -1,
      top: vh(-y * 100),
      left: vh(-SCRIM_PAD.side),
      right: vh(-SCRIM_PAD.side),
      bottom: vh(-SCRIM_PAD.bottom),
      background: "linear-gradient(to bottom, rgba(0,0,0,0.6), rgba(0,0,0,0))",
      WebkitMaskImage: "linear-gradient(to right, transparent, black 12%, black 88%, transparent)",
      maskImage: "linear-gradient(to right, transparent, black 12%, black 88%, transparent)",
    }}
  />
);

const TILES = new Set<HudPiece["shape"]>(["pill", "bar", "blocks"]);
const plated = (piece: HudPiece) => !!(piece.style.bg || piece.style.finish || piece.style.frame) && !piece.style.skew;

/** A row of plates reads as one set: every plate as tall as the tallest, and tiles with their name above as wide as the
 *  widest, so no edge in the row is a few pixels off its neighbours. */
function rowOf(group: PieceGroup): CSSProperties {
  if (group.flow !== "row" || group.pieces.length < 2 || !group.pieces.every((piece) => TILES.has(piece.shape) && plated(piece))) return {};
  if (group.pieces.every((piece) => piece.style.labelAbove)) return { display: "grid", gridAutoFlow: "column", gridAutoColumns: "1fr", alignItems: "stretch" };
  return { alignItems: "stretch" };
}

export const GroupView: FC<{ group: PieceGroup; source: LiveSource; locale: string }> = ({ group, source, locale }) => (
  <div
    data-group={group.key}
    style={{
      ...plateOf(group),
      ...(group.pieces[0]?.style.scrim ? { isolation: "isolate" } : {}),
      position: "absolute",
      left: `${group.x * 100}%`,
      top: `${group.y * 100}%`,
      transform: SHIFT[group.anchor],
      display: "flex",
      flexDirection: group.flow,
      alignItems: group.flow === "column" ? "stretch" : "center",
      gap: vh(group.gap),
      ...rowOf(group),
    }}
  >
    {group.pieces[0]?.style.scrim && <Scrim y={group.y} />}
    {group.pieces.map((piece, index) => <PieceView key={piece.id} piece={piece} source={source} locale={locale} joint={jointOf(group, index)} />)}
  </div>
);
