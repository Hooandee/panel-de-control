import { FC, useCallback, useEffect, useId, useLayoutEffect, useRef, type CSSProperties } from "react";

import { DASH, LABELS, colorFor, formatValue, fraction, graphTop, rangeOf } from "../core/format";
import type { PieceGroup } from "../core/groups";
import type { HudPiece, HudSnapshot } from "../core/types";
import { FONT_FAMILY, FONT_STYLE, FONT_WEIGHT } from "./fonts";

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
  return snapshot.values[piece.metric] ?? null;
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

function textOf(piece: HudPiece, value: number | null, locale: string): { text: string; unit: string } {
  if (piece.metric === "clock") return { text: clockText(locale), unit: "" };
  return piece.metric ? formatValue(piece.metric, value, locale) : { text: piece.text ?? "", unit: "" };
}

/** One percent of the surface height: the screen in game, the preview box in the HUD section. */
const vh = (value: number) => `calc(var(--pdc-hud-u, 1vh) * ${value})`;

/** Where a piece sits in a column group without gap: the group paints one plate, so the pieces draw none of their own. */
export type Joint = "first" | "middle" | "last";

const SHADOWS: Record<string, (color: string) => string | undefined> = {
  glow: (color) => `0 0 0.18em ${color}b3, 0 0 0.55em ${color}66`,
  soft: () => "0 0.08em 0.25em rgba(0,0,0,0.65)",
};

const BAR = "0.22em";

const PAD = "0.32em 0.5em";
/** Rows of a joined column read as lines of one plate: the inner edges lose most of their padding. */
const JOINT_PAD: Record<Joint, string> = { first: "0.32em 0.5em 0.14em", middle: "0.14em 0.5em", last: "0.14em 0.5em 0.32em" };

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
    gap: "0.3em",
    whiteSpace: "nowrap",
    fontVariantNumeric: "tabular-nums",
    ...(joint ? { padding: JOINT_PAD[joint] } : {}),
    ...(boxed && !joint && (style.bg || style.border || skew) ? {
      padding: isTagged(piece) ? 0 : PAD,
      background: style.bg,
      ...(skew ? { transform: `skewX(${skew}deg)`, position: "relative" } : { border: style.border ? `${vh(0.12)} solid ${style.border}` : undefined }),
      borderRadius: skew ? 0 : vh(style.radius / 8),
      boxShadow: style.shadow === "soft" ? `0 ${vh(0.5)} ${vh(1.6)} rgba(0,0,0,0.3)` : undefined,
    } : {}),
  };
}

const small: CSSProperties = { fontSize: "0.66em", opacity: 0.75, letterSpacing: "0.04em" };

function secondary(piece: HudPiece, unit = false): CSSProperties {
  const { accent, lower } = piece.style;
  const tinted = accent && !(unit && isTagged(piece));
  return { ...small, ...(tinted ? { color: accent, opacity: 1 } : {}), ...(lower ? { textTransform: "lowercase" } : {}) };
}

function labelOf(piece: HudPiece): string {
  if (!piece.metric || !piece.style.label) return "";
  return piece.text || LABELS[piece.metric];
}

/** Monospaced faces give the decimal mark and the degree sign a full cell; those two are set in a narrow one so "11,5" and "°C" read as one. */
const TIGHT = new Set(["b612"]);
const narrow = { display: "inline-block", width: "0.32em", textAlign: "center" } as const;

function writeValue(node: HTMLElement, text: string, tight: boolean): void {
  const at = tight ? text.search(/[.,]/) : -1;
  if (at < 0) {
    node.textContent = text;
    return;
  }
  const mark = node.ownerDocument.createElement("span");
  mark.textContent = text[at];
  Object.assign(mark.style, narrow);
  node.replaceChildren(text.slice(0, at), mark, text.slice(at + 1));
}

/** Michroma draws the degree sign as a ring and the percent sign crushed, so units of that face are set in Inter. */
const unitFace = (piece: HudPiece): CSSProperties => (piece.style.font === "michroma" ? { fontFamily: FONT_FAMILY.inter, fontWeight: FONT_WEIGHT.inter } : {});

const unitText = (unit: string, tight: boolean) => (tight && unit.startsWith("°") ? <><span style={narrow}>°</span>{unit.slice(1)}</> : unit);

const Readout: FC<{ piece: HudPiece; source: LiveSource; locale: string; boxed: boolean; joint?: Joint }> = ({ piece, source, locale, boxed, joint }) => {
  const root = useRef<HTMLDivElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    if (value.current) writeValue(value.current, textOf(piece, reading, locale).text, TIGHT.has(piece.style.font));
    if (root.current) root.current.style.color = colorFor(piece.style, reading);
  }, [piece, locale]);
  useLive(source, apply);
  const { style } = piece;
  const tight = TIGHT.has(style.font);
  const label = labelOf(piece);
  const unit = piece.metric && style.unit ? formatValue(piece.metric, null, locale).unit : "";
  const skew = style.skew ?? 0;
  const upright: CSSProperties = skew ? { display: "inline-block", transform: `skewX(${-skew}deg)` } : {};
  const tagged = isTagged(piece);
  return (
    <div ref={root} className="pdc-hud-piece" data-piece={piece.id} style={frame(piece, boxed, joint)}>
      {skew !== 0 && style.border && <span style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: BAR, background: style.border }} />}
      {label && (tagged
        ? <span style={{ background: style.tag, padding: PAD, minWidth: "3.4ch", alignSelf: "stretch", display: "inline-flex", alignItems: "center" }}><span style={{ ...secondary(piece), fontSize: "0.8em", opacity: 1, ...upright }}>{label}</span></span>
        : <span style={{ ...secondary(piece), ...upright }}>{label}</span>)}
      <span style={{ display: "inline-flex", alignItems: "center", gap: "0.3em", ...(tagged ? { flex: 1, justifyContent: "flex-end", padding: PAD } : {}) }}>
        <span style={upright}><span ref={value} data-value>{piece.kind === "text" ? piece.text : DASH}</span></span>
        {unit && <span style={{ ...secondary(piece, true), ...unitFace(piece), ...upright }}>{unitText(unit, tight)}</span>}
      </span>
    </div>
  );
};

const Ring: FC<{ piece: HudPiece; source: LiveSource; locale: string }> = ({ piece, source, locale }) => {
  const arc = useRef<SVGCircleElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    const color = colorFor(piece.style, reading);
    if (arc.current) {
      arc.current.setAttribute("stroke-dasharray", `${(fraction(piece.metric!, reading) * 88).toFixed(1)} 88`);
      arc.current.setAttribute("stroke", color);
    }
    if (value.current) value.current.textContent = textOf(piece, reading, locale).text;
  }, [piece, locale]);
  useLive(source, apply);
  const unit = piece.style.unit ? formatValue(piece.metric!, null, locale).unit : "";
  return (
    <div className="pdc-hud-piece" data-piece={piece.id} style={{ ...frame(piece, true), color: "#ffffff" }}>
      <svg viewBox="0 0 36 36" style={{ width: "2.2em", height: "2.2em", display: "block" }}>
        <circle cx="18" cy="18" r="14" fill="none" stroke="rgba(255,255,255,0.22)" strokeWidth="4" />
        <circle ref={arc} cx="18" cy="18" r="14" fill="none" stroke={piece.style.color} strokeWidth="4" strokeLinecap="round" strokeDasharray="0 88" transform="rotate(-90 18 18)" />
      </svg>
      {(piece.style.label || piece.style.unit) && (
        <span style={{ display: "inline-flex", flexDirection: "column", gap: "0.15em" }}>
          <span style={{ fontSize: "0.85em" }}><span ref={value} data-value>{DASH}</span>{unit && <span style={{ ...small, ...unitFace(piece) }}> {unit}</span>}</span>
          {piece.style.label && <span style={small}>{LABELS[piece.metric!]}</span>}
        </span>
      )}
    </div>
  );
};

const Bar: FC<{ piece: HudPiece; source: LiveSource; locale: string }> = ({ piece, source, locale }) => {
  const fill = useRef<HTMLSpanElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    if (fill.current) {
      fill.current.style.width = `${(fraction(piece.metric!, reading) * 100).toFixed(1)}%`;
      fill.current.style.background = colorFor(piece.style, reading);
    }
    if (value.current) value.current.textContent = textOf(piece, reading, locale).text;
  }, [piece, locale]);
  useLive(source, apply);
  const unit = piece.style.unit ? formatValue(piece.metric!, null, locale).unit : "";
  return (
    <div className="pdc-hud-piece" data-piece={piece.id} style={{ ...frame(piece, true), color: "#ffffff", flexDirection: "column", alignItems: "stretch", gap: "0.3em", letterSpacing: "0.08em" }}>
      <span style={{ display: "flex", justifyContent: "space-between", gap: "0.6em" }}>
        {piece.style.label && <span>{LABELS[piece.metric!]}</span>}
        <span><span ref={value} data-value>{DASH}</span><span style={unitFace(piece)}>{unit}</span></span>
      </span>
      <span style={{ display: "block", width: "7em", height: "0.45em", borderRadius: "0.25em", background: "rgba(255,255,255,0.18)", overflow: "hidden" }}>
        <span ref={fill} style={{ display: "block", height: "100%", width: "0%", background: piece.style.color }} />
      </span>
    </div>
  );
};

function seriesOf(piece: HudPiece, snapshot: HudSnapshot, history: number[]): number[] {
  if (piece.metric === "frametime") return snapshot.series.frametime;
  if (piece.metric === "fps") return snapshot.series.fps;
  const reading = valueOf(piece, snapshot);
  if (reading !== null) {
    history.push(reading);
    if (history.length > HISTORY) history.shift();
  }
  return history;
}

/** A lab scope's screen: 10 by 8 divisions, the centre lines a little brighter. */
function drawGraticule(context: CanvasRenderingContext2D, width: number, height: number, ratio: number, color: string): void {
  context.lineWidth = ratio;
  context.strokeStyle = color;
  const line = (x0: number, y0: number, x1: number, y1: number, alpha: number) => {
    context.globalAlpha = alpha;
    context.beginPath();
    context.moveTo(x0, y0);
    context.lineTo(x1, y1);
    context.stroke();
  };
  for (let i = 0; i <= 10; i++) {
    const x = Math.round((i / 10) * (width - ratio)) + ratio / 2;
    line(x, 0, x, height, i === 5 ? 0.3 : 0.18);
  }
  for (let j = 0; j <= 8; j++) {
    const y = Math.round((j / 8) * (height - ratio)) + ratio / 2;
    line(0, y, width, y, j === 4 ? 0.3 : 0.18);
  }
  context.globalAlpha = 1;
}

const Graph: FC<{ piece: HudPiece; source: LiveSource; locale: string; joint?: Joint }> = ({ piece, source, locale, joint }) => {
  const canvas = useRef<HTMLCanvasElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const history = useRef<number[]>([]);
  const last = useRef<HudSnapshot | null>(null);
  const size = useRef({ width: 1, height: 1, ratio: 1 });
  const graticule = piece.style.grid === "graticule";

  const draw = useCallback(() => {
    const node = canvas.current;
    if (!node) return;
    const { width, height, ratio } = size.current;
    if (node.width !== width || node.height !== height) {
      node.width = width;
      node.height = height;
    }
    const context = node.getContext("2d");
    if (!context) return;
    context.clearRect(0, 0, width, height);
    if (graticule) drawGraticule(context, width, height, ratio, piece.style.color);
    const snapshot = last.current;
    const points = snapshot ? seriesOf(piece, snapshot, history.current) : [];
    if (points.length < 2) return;
    const top = graphTop(piece.metric!, points);
    context.strokeStyle = colorFor(piece.style, valueOf(piece, snapshot));
    context.lineWidth = 1.6 * ratio;
    context.lineJoin = "round";
    if (graticule) {
      context.shadowColor = context.strokeStyle;
      context.shadowBlur = 4 * ratio;
    }
    context.beginPath();
    points.forEach((point, index) => {
      const x = (index / (points.length - 1)) * width;
      const y = height - (point / top) * (height - context.lineWidth) - context.lineWidth / 2;
      if (index === 0) context.moveTo(x, y);
      else context.lineTo(x, y);
    });
    context.stroke();
  }, [piece, graticule]);

  // Measured on resize, not per snapshot: reading the size forces a layout in Steam's window.
  useLayoutEffect(() => {
    const node = canvas.current;
    if (!node) return;
    const measure = () => {
      const ratio = node.ownerDocument.defaultView?.devicePixelRatio ?? 1;
      size.current = { width: Math.max(1, Math.round(node.clientWidth * ratio)), height: Math.max(1, Math.round(node.clientHeight * ratio)), ratio };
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
    if (value.current) value.current.textContent = textOf(piece, valueOf(piece, snapshot), locale).text;
    draw();
  }, [piece, locale, draw]);
  useLive(source, apply);
  return (
    <div className="pdc-hud-piece" data-piece={piece.id} style={frame(piece, true, joint)}>
      {labelOf(piece) && <span style={secondary(piece)}>{labelOf(piece)}</span>}
      <canvas ref={canvas} style={graticule ? { width: "8em", height: "6.4em", display: "block" } : { width: "6em", height: "1.6em", display: "block" }} />
      {piece.style.unit && <span style={{ fontSize: "0.7em" }}><span ref={value} data-value>{DASH}</span><span style={{ ...secondary(piece), ...unitFace(piece) }}> {formatValue(piece.metric!, null, locale).unit}</span></span>}
    </div>
  );
};

const Gauge: FC<{ piece: HudPiece; source: LiveSource; locale: string; joint?: Joint }> = ({ piece, source, locale, joint }) => {
  const arc = useRef<SVGPathElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    if (arc.current) {
      arc.current.setAttribute("stroke-dasharray", `${(fraction(piece.metric!, reading) * 100).toFixed(1)} 100`);
      arc.current.setAttribute("stroke", colorFor(piece.style, reading));
      arc.current.style.visibility = reading === null ? "hidden" : "visible";
    }
    if (value.current) value.current.textContent = textOf(piece, reading, locale).text;
  }, [piece, locale]);
  useLive(source, apply);
  const unit = piece.style.unit ? formatValue(piece.metric!, null, locale).unit : "";
  return (
    <div className="pdc-hud-piece" data-piece={piece.id} style={{ ...frame(piece, true, joint), color: piece.style.accent ?? "#ffffff", position: "relative", display: "inline-block" }}>
      <svg viewBox="0 0 120 66" style={{ width: "5em", height: "2.75em", display: "block" }}>
        <path d="M10 60 A50 50 0 0 1 110 60" fill="none" stroke="rgba(255,255,255,0.18)" strokeWidth="8" strokeLinecap="round" />
        <path ref={arc} d="M10 60 A50 50 0 0 1 110 60" pathLength={100} fill="none" stroke={piece.style.color} strokeWidth="8" strokeLinecap="round" strokeDasharray="0 100" />
      </svg>
      <span style={{ position: "absolute", left: 0, right: 0, bottom: "0.1em", textAlign: "center", display: "flex", flexDirection: "column", alignItems: "center", gap: "0.12em" }}>
        <span ref={value} data-value style={{ fontSize: "1.05em" }}>{DASH}</span>
        {unit && <span style={{ ...small, ...unitFace(piece), fontSize: "0.6em", letterSpacing: "0.1em" }}>{unit}</span>}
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
    if (value.current) value.current.textContent = textOf(piece, reading, locale).text;
    if (root.current) root.current.style.color = colorFor(piece.style, reading);
  }, [piece, locale]);
  useLive(source, apply);
  const label = labelOf(piece);
  const unit = piece.style.unit ? formatValue(piece.metric!, null, locale).unit : "";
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
  const layers = useRef<Array<HTMLDivElement | null>>([]);
  const numerals = useRef<Array<HTMLDivElement | null>>([]);
  const value = useRef<HTMLSpanElement>(null);
  const pointer = useRef<HTMLDivElement>(null);
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    const at = reading === null ? 0 : Math.min(TAPE_MAX, Math.max(0, reading));
    const shift = `translateY(${(TAPE_HEIGHT / 2 - (TAPE_MAX - at) * TAPE_EM).toFixed(2)}em)`;
    for (const layer of layers.current) {
      if (layer) {
        layer.style.transform = shift;
        layer.style.opacity = reading === null ? "0" : "1";
      }
    }
    // Numerals only show while they sit wholly inside the strip, so none is ever cut off.
    numerals.current.forEach((node, index) => {
      if (node) node.style.visibility = Math.abs(index * 2 * TAPE_STEP - at) * TAPE_EM <= TAPE_HEIGHT / 2 - NUMERAL_MARGIN ? "visible" : "hidden";
    });
    if (value.current) value.current.textContent = textOf(piece, reading, locale).text;
    if (pointer.current) pointer.current.style.color = colorFor(piece.style, reading);
  }, [piece, locale]);
  useLive(source, apply);
  const { style } = piece;
  const ticks = Array.from({ length: TAPE_MAX / TAPE_STEP + 1 }, (_, index) => index * TAPE_STEP);
  const majors = ticks.filter((tick) => tick % (2 * TAPE_STEP) === 0);
  const top = (tick: number) => `${((TAPE_MAX - tick) * TAPE_EM).toFixed(2)}em`;
  const layer = (): CSSProperties => ({ position: "absolute", left: 0, top: 0, width: "100%", height: `${TAPE_MAX * TAPE_EM}em`, willChange: "transform" });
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

const Dial: FC<{ piece: HudPiece; source: LiveSource; locale: string }> = ({ piece, source, locale }) => {
  const needle = useRef<SVGGElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const shade = useId();
  const metric = piece.metric!;
  const [low, high] = rangeOf(metric);
  const { style } = piece;
  const numerals = style.accent ?? style.color;
  const angleOf = (reading: number) => DIAL_START + DIAL_SWEEP * Math.min(1, Math.max(0, (reading - low) / (high - low)));
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    if (needle.current) {
      needle.current.setAttribute("transform", `rotate(${reading === null ? DIAL_START : angleOf(reading)} 50 50)`);
      needle.current.style.visibility = reading === null ? "hidden" : "visible";
    }
    if (value.current) {
      value.current.textContent = textOf(piece, reading, locale).text;
      value.current.style.color = reading === null ? numerals : colorFor(style, reading);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [piece, locale]);
  useLive(source, apply);
  const zones = (style.colorRule?.stops ?? [{ at: low, color: style.accent ?? style.color }]).map((stop, index, all) => ({
    from: Math.max(low, Math.min(high, index === 0 ? low : stop.at)),
    to: Math.max(low, Math.min(high, all[index + 1]?.at ?? high)),
    color: stop.color,
  }));
  const zoneAt = (reading: number) => [...zones].reverse().find((zone) => reading >= zone.from)?.color ?? zones[0].color;
  const step = (high - low) / 12;
  const marks = Array.from({ length: 13 }, (_, index) => low + index * step);
  const arcs = zones.filter((zone) => zone.to > zone.from).map((zone) => {
    const [x0, y0] = polar(angleOf(zone.from), 31);
    const [x1, y1] = polar(angleOf(zone.to), 31);
    const large = angleOf(zone.to) - angleOf(zone.from) > 180 ? 1 : 0;
    return <path key={zone.from} d={`M${x0.toFixed(2)} ${y0.toFixed(2)} A31 31 0 ${large} 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`} fill="none" stroke={zone.color} strokeWidth="3" />;
  });
  return (
    <div className="pdc-hud-piece" data-piece={piece.id} style={{ ...frame(piece, false), display: "block", position: "relative", width: "7em", height: "7em" }}>
      <svg viewBox="0 0 100 100" style={{ width: "100%", height: "100%", display: "block" }}>
        <defs>
          <radialGradient id={shade}>
            <stop offset="62%" stopColor="rgba(0,0,0,0)" />
            <stop offset="100%" stopColor="rgba(0,0,0,0.6)" />
          </radialGradient>
        </defs>
        <circle cx="50" cy="50" r="49" fill={style.bg ?? "none"} stroke={style.border} strokeWidth="1" />
        <circle cx="50" cy="50" r="49" fill={`url(#${shade})`} />
        {arcs}
        {marks.map((mark, index) => {
          const major = index % 2 === 0;
          const [x0, y0] = polar(angleOf(mark), 30);
          const [x1, y1] = polar(angleOf(mark), major ? 25 : 27.5);
          return <line key={mark} x1={x0} y1={y0} x2={x1} y2={y1} stroke={zoneAt(mark)} strokeWidth={major ? 2 : 1.2} />;
        })}
        {marks.filter((_, index) => index % 4 === 0).map((mark) => {
          const [x, y] = polar(angleOf(mark), 40.5);
          return <text key={mark} data-tick x={x} y={y} fill={numerals} fontSize="6.5" textAnchor="middle" dominantBaseline="central">{Math.round(mark)}</text>;
        })}
        <g ref={needle} transform={`rotate(${DIAL_START} 50 50)`} style={{ visibility: "hidden" }}>
          <line x1="44" y1="50" x2="79" y2="50" stroke={style.color} strokeWidth="2.6" strokeLinecap="round" />
        </g>
        <circle cx="50" cy="50" r="4.5" fill={style.color} />
      </svg>
      <span ref={value} data-value style={{ position: "absolute", left: 0, right: 0, top: "75%", textAlign: "center", fontSize: "0.8em", color: numerals }}>{DASH}</span>
    </div>
  );
};

export const PieceView: FC<{ piece: HudPiece; source: LiveSource; locale: string; joint?: Joint }> = ({ piece, source, locale, joint }) => {
  const metric = piece.kind === "metric";
  switch (piece.shape) {
    case "ring": return <Ring piece={piece} source={source} locale={locale} />;
    case "bar": return <Bar piece={piece} source={source} locale={locale} />;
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
  const { bg, border, radius } = group.pieces[0].style;
  return { background: bg, border: border ? `${vh(0.12)} solid ${border}` : undefined, borderRadius: vh(radius / 8) };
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
      background: "linear-gradient(to bottom, rgba(0,0,0,0.45), rgba(0,0,0,0))",
      WebkitMaskImage: "linear-gradient(to right, transparent, black 12%, black 88%, transparent)",
      maskImage: "linear-gradient(to right, transparent, black 12%, black 88%, transparent)",
    }}
  />
);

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
    }}
  >
    {group.pieces[0]?.style.scrim && <Scrim y={group.y} />}
    {group.pieces.map((piece, index) => <PieceView key={piece.id} piece={piece} source={source} locale={locale} joint={jointOf(group, index)} />)}
  </div>
);
