import { FC, useCallback, useEffect, useLayoutEffect, useRef, type CSSProperties } from "react";

import { DASH, LABELS, colorFor, formatValue, fraction, graphTop } from "../core/format";
import type { PieceGroup } from "../core/groups";
import type { HudPiece, HudSnapshot } from "../core/types";
import { FONT_FAMILY } from "./fonts";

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

function frame(piece: HudPiece, boxed: boolean): CSSProperties {
  const { style } = piece;
  const shadow = style.shadow === "glow"
    ? `0 0 0.35em ${style.color}, 0 0 0.9em ${style.color}99`
    : style.shadow === "soft" ? "0 0.08em 0.25em rgba(0,0,0,0.65)" : undefined;
  return {
    fontFamily: FONT_FAMILY[style.font],
    fontSize: vh(style.size),
    fontWeight: 700,
    lineHeight: 1,
    color: style.color,
    opacity: style.opacity,
    textShadow: shadow,
    display: "inline-flex",
    alignItems: "center",
    gap: "0.3em",
    whiteSpace: "nowrap",
    fontVariantNumeric: "tabular-nums",
    ...(boxed && (style.bg || style.border) ? {
      padding: "0.32em 0.5em",
      background: style.bg,
      border: style.border ? `${vh(0.12)} solid ${style.border}` : undefined,
      borderRadius: vh(style.radius / 8),
      boxShadow: style.shadow === "soft" ? `0 ${vh(0.5)} ${vh(1.6)} rgba(0,0,0,0.3)` : undefined,
    } : {}),
  };
}

const small: CSSProperties = { fontSize: "0.55em", opacity: 0.75, letterSpacing: "0.04em" };

const Readout: FC<{ piece: HudPiece; source: LiveSource; locale: string; boxed: boolean }> = ({ piece, source, locale, boxed }) => {
  const root = useRef<HTMLDivElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    if (value.current) value.current.textContent = textOf(piece, reading, locale).text;
    if (root.current) root.current.style.color = colorFor(piece.style, reading);
  }, [piece, locale]);
  useLive(source, apply);
  const label = piece.metric && piece.style.label ? LABELS[piece.metric] : "";
  const unit = piece.metric && piece.style.unit ? formatValue(piece.metric, null, locale).unit : "";
  return (
    <div ref={root} className="pdc-hud-piece" data-piece={piece.id} style={frame(piece, boxed)}>
      {label && <span style={small}>{label}</span>}
      <span ref={value} data-value>{piece.kind === "text" ? piece.text : DASH}</span>
      {unit && <span style={small}>{unit}</span>}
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
          <span style={{ fontSize: "0.85em" }}><span ref={value} data-value>{DASH}</span>{unit && <span style={small}> {unit}</span>}</span>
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
        <span><span ref={value} data-value>{DASH}</span>{unit}</span>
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

const Graph: FC<{ piece: HudPiece; source: LiveSource; locale: string }> = ({ piece, source, locale }) => {
  const canvas = useRef<HTMLCanvasElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const history = useRef<number[]>([]);
  const last = useRef<HudSnapshot | null>(null);
  const size = useRef({ width: 1, height: 1, ratio: 1 });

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
    const snapshot = last.current;
    const points = snapshot ? seriesOf(piece, snapshot, history.current) : [];
    if (points.length < 2) return;
    const top = graphTop(piece.metric!, points);
    context.strokeStyle = colorFor(piece.style, valueOf(piece, snapshot));
    context.lineWidth = 1.6 * ratio;
    context.lineJoin = "round";
    context.beginPath();
    points.forEach((point, index) => {
      const x = (index / (points.length - 1)) * width;
      const y = height - (point / top) * (height - context.lineWidth) - context.lineWidth / 2;
      if (index === 0) context.moveTo(x, y);
      else context.lineTo(x, y);
    });
    context.stroke();
  }, [piece]);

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
    <div className="pdc-hud-piece" data-piece={piece.id} style={frame(piece, true)}>
      {piece.style.label && LABELS[piece.metric!] && <span style={small}>{LABELS[piece.metric!]}</span>}
      <canvas ref={canvas} style={{ width: "6em", height: "1.6em", display: "block" }} />
      {piece.style.unit && <span style={{ fontSize: "0.7em" }}><span ref={value} data-value>{DASH}</span><span style={small}> {formatValue(piece.metric!, null, locale).unit}</span></span>}
    </div>
  );
};

const Gauge: FC<{ piece: HudPiece; source: LiveSource; locale: string }> = ({ piece, source, locale }) => {
  const arc = useRef<SVGPathElement>(null);
  const value = useRef<HTMLSpanElement>(null);
  const apply = useCallback((snapshot: HudSnapshot | null) => {
    const reading = valueOf(piece, snapshot);
    if (arc.current) {
      arc.current.setAttribute("stroke-dasharray", `${(fraction(piece.metric!, reading) * 100).toFixed(1)} 100`);
      arc.current.setAttribute("stroke", colorFor(piece.style, reading));
    }
    if (value.current) value.current.textContent = textOf(piece, reading, locale).text;
  }, [piece, locale]);
  useLive(source, apply);
  const unit = piece.style.unit ? formatValue(piece.metric!, null, locale).unit : "";
  return (
    <div className="pdc-hud-piece" data-piece={piece.id} style={{ ...frame(piece, true), color: "#ffffff", position: "relative", display: "inline-block" }}>
      <svg viewBox="0 0 120 66" style={{ width: "5em", height: "2.75em", display: "block" }}>
        <path d="M10 60 A50 50 0 0 1 110 60" fill="none" stroke="rgba(255,255,255,0.18)" strokeWidth="8" strokeLinecap="round" />
        <path ref={arc} d="M10 60 A50 50 0 0 1 110 60" pathLength={100} fill="none" stroke={piece.style.color} strokeWidth="8" strokeLinecap="round" strokeDasharray="0 100" />
      </svg>
      <span style={{ position: "absolute", left: 0, right: 0, bottom: "0.1em", textAlign: "center", display: "flex", flexDirection: "column", alignItems: "center", gap: "0.12em" }}>
        <span ref={value} data-value style={{ fontSize: "1.05em" }}>{DASH}</span>
        {unit && <span style={{ ...small, fontSize: "0.4em", letterSpacing: "0.15em" }}>{unit}</span>}
      </span>
    </div>
  );
};

export const PieceView: FC<{ piece: HudPiece; source: LiveSource; locale: string }> = ({ piece, source, locale }) => {
  switch (piece.shape) {
    case "ring": return <Ring piece={piece} source={source} locale={locale} />;
    case "bar": return <Bar piece={piece} source={source} locale={locale} />;
    case "graph": return <Graph piece={piece} source={source} locale={locale} />;
    case "gauge": return <Gauge piece={piece} source={source} locale={locale} />;
    default: return <Readout piece={piece} source={source} locale={locale} boxed={piece.shape === "pill"} />;
  }
};

const SHIFT: Record<PieceGroup["anchor"], string> = {
  tl: "none", tr: "translateX(-100%)", bl: "translateY(-100%)", br: "translate(-100%, -100%)",
  tc: "translateX(-50%)", bc: "translate(-50%, -100%)",
};

export const GroupView: FC<{ group: PieceGroup; source: LiveSource; locale: string }> = ({ group, source, locale }) => (
  <div
    data-group={group.key}
    style={{
      position: "absolute",
      left: `${group.x * 100}%`,
      top: `${group.y * 100}%`,
      transform: SHIFT[group.anchor],
      display: "flex",
      alignItems: "center",
      gap: vh(0.8),
    }}
  >
    {group.pieces.map((piece) => <PieceView key={piece.id} piece={piece} source={source} locale={locale} />)}
  </div>
);
