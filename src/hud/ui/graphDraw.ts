import { isFrameMargin } from "../core/types";
/** Frame-time and FPS history drawn on a canvas in device pixels: the curve passes through every sample, so a hitch keeps its full height. */

export interface GraphRef { value: number; label: string }

export interface GraphLook {
  /** Trace color: the piece's color rule applied to the latest sample. */
  color: string;
  /** Piece color: the grid, the baseline and the reference lines are this color at low opacity. */
  base: string;
  font: string;
  /** Device pixels per CSS pixel. */
  ratio: number;
  /** Font size of the reference labels in device pixels. */
  fontPx: number;
  graticule: boolean;
  refs: GraphRef[];
  /** Maximum of the vertical scale. */
  top: number;
  bottom?: number;
}

/** Budgets worth a line: two and four frames at 60 FPS for frame time, the usual caps for FPS. */
export function refsOf(metric: string | undefined): GraphRef[] {
  if (isFrameMargin(metric)) return [{ value: 0, label: "0 ms" }];
  if (metric === "frametime") return [{ value: 16.7, label: "16.7" }, { value: 33.3, label: "33.3" }];
  if (metric === "fps") return [{ value: 30, label: "30" }, { value: 60, label: "60" }];
  return [];
}

/** A lab scope's screen: 10 by 8 divisions, the centre lines a little brighter and graduated. */
export function drawGraticule(context: CanvasRenderingContext2D, width: number, height: number, ratio: number, color: string): void {
  context.lineWidth = ratio;
  context.strokeStyle = color;
  const line = (x0: number, y0: number, x1: number, y1: number, alpha: number) => {
    context.globalAlpha = alpha;
    context.beginPath();
    context.moveTo(x0, y0);
    context.lineTo(x1, y1);
    context.stroke();
  };
  const xs: number[] = [];
  const ys: number[] = [];
  for (let i = 0; i <= 10; i++) xs.push(Math.round((i / 10) * (width - ratio)) + ratio / 2);
  for (let j = 0; j <= 8; j++) ys.push(Math.round((j / 8) * (height - ratio)) + ratio / 2);
  xs.forEach((x, i) => line(x, 0, x, height, i === 5 ? 0.3 : 0.16));
  ys.forEach((y, j) => line(0, y, width, y, j === 4 ? 0.3 : 0.16));
  // Five graduations per division along the centre axes, unless a division is too small to hold them.
  const tick = 3 * ratio;
  for (let i = 0; i < 50 && width > 160 * ratio; i++) {
    if (i % 5 === 0) continue;
    const x = Math.round((i / 50) * (width - ratio)) + ratio / 2;
    line(x, ys[4] - tick, x, ys[4] + tick, 0.3);
  }
  for (let j = 0; j < 40 && height > 130 * ratio; j++) {
    if (j % 5 === 0) continue;
    const y = Math.round((j / 40) * (height - ratio)) + ratio / 2;
    line(xs[5] - tick, y, xs[5] + tick, y, 0.3);
  }
  context.globalAlpha = 1;
}

/**
 * Monotone cubic (Fritsch-Carlson): smooth between samples and never beyond them, so a spike is drawn at its true height instead of being rounded off.
 */
function trace(context: CanvasRenderingContext2D, xs: number[], ys: number[]): void {
  const count = xs.length;
  const slopes: number[] = new Array(count - 1);
  for (let i = 0; i < count - 1; i++) slopes[i] = (ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]);
  const tangents: number[] = new Array(count);
  tangents[0] = slopes[0];
  tangents[count - 1] = slopes[count - 2];
  for (let i = 1; i < count - 1; i++) tangents[i] = slopes[i - 1] * slopes[i] <= 0 ? 0 : (slopes[i - 1] + slopes[i]) / 2;
  for (let i = 0; i < count - 1; i++) {
    if (slopes[i] === 0) {
      tangents[i] = 0;
      tangents[i + 1] = 0;
      continue;
    }
    const a = tangents[i] / slopes[i];
    const b = tangents[i + 1] / slopes[i];
    const norm = a * a + b * b;
    if (norm > 9) {
      const scale = 3 / Math.sqrt(norm);
      tangents[i] = scale * a * slopes[i];
      tangents[i + 1] = scale * b * slopes[i];
    }
  }
  context.moveTo(xs[0], ys[0]);
  for (let i = 0; i < count - 1; i++) {
    const dx = (xs[i + 1] - xs[i]) / 3;
    context.bezierCurveTo(xs[i] + dx, ys[i] + tangents[i] * dx, xs[i + 1] - dx, ys[i + 1] - tangents[i + 1] * dx, xs[i + 1], ys[i + 1]);
  }
}

const CASING = "rgba(0,0,0,0.42)";

const crisp = (value: number) => Math.round(value - 0.5) + 0.5;

export function drawGraph(context: CanvasRenderingContext2D, width: number, height: number, points: number[], look: GraphLook): void {
  const { ratio, top } = look;
  const line = Math.max(2, Math.round(1.6 * ratio));
  const inset = Math.ceil(line * 1.5);
  const floor = height - 1;
  const bottom = look.bottom ?? 0;
  const yOf = (value: number) => floor - inset - ((Math.min(value, top) - bottom) / (top - bottom)) * (floor - 2 * inset);

  const count = points.length;
  const xs: number[] = new Array(count);
  const ys: number[] = new Array(count);
  const left = Math.ceil(line * 2.2);
  const span = width - 2 * left;
  for (let i = 0; i < count; i++) {
    xs[i] = left + (i / (count - 1)) * span;
    ys[i] = yOf(points[i]);
  }

  context.clearRect(0, 0, width, height);

  // Area: the trace's color, solid, then faded out toward the baseline with a destination-in mask.
  if (count >= 2) {
    context.beginPath();
    trace(context, xs, ys);
    context.lineTo(xs[count - 1], floor);
    context.lineTo(xs[0], floor);
    context.closePath();
    context.fillStyle = look.color;
    context.fill();
    const fade = context.createLinearGradient(0, inset, 0, floor);
    fade.addColorStop(0, "rgba(0,0,0,0.34)");
    fade.addColorStop(1, "rgba(0,0,0,0)");
    context.globalCompositeOperation = "destination-in";
    context.fillStyle = fade;
    context.fillRect(0, 0, width, height);
    context.globalCompositeOperation = "source-over";
  }

  if (look.graticule) drawGraticule(context, width, height, ratio, look.base);

  // One device pixel hairlines, snapped to the pixel grid, each with a one pixel dark edge so they hold over a bright frame.
  context.shadowColor = CASING;
  context.shadowOffsetY = 1;
  context.lineWidth = 1;
  context.strokeStyle = look.base;
  context.fillStyle = look.base;
  context.textBaseline = "bottom";
  context.font = `${look.fontPx}px ${look.font}`;
  context.setLineDash([Math.round(3 * ratio), Math.round(3 * ratio)]);
  for (const ref of look.refs) {
    if (ref.value > top * 0.985) continue;
    const y = crisp(yOf(ref.value));
    context.globalAlpha = look.graticule ? 0.42 : 0.3;
    context.beginPath();
    context.moveTo(0, y);
    context.lineTo(width, y);
    context.stroke();
    context.globalAlpha = 0.6;
    if (height >= 30 * ratio) context.fillText(ref.label, Math.round(3 * ratio), y - Math.round(1.5 * ratio));
  }
  context.setLineDash([]);
  context.globalAlpha = 0.4;
  const baseline = crisp(floor);
  context.beginPath();
  context.moveTo(0, baseline);
  context.lineTo(width, baseline);
  context.stroke();
  context.globalAlpha = 1;
  context.shadowColor = "transparent";
  context.shadowOffsetY = 0;

  if (count < 2) return;
  context.lineWidth = line;
  context.lineJoin = "round";
  context.lineCap = "round";
  // Casing: a darker, wider pass under the trace, so a white or pale trace still reads over a bright frame.
  context.strokeStyle = CASING;
  context.lineWidth = line + 2 * ratio;
  context.beginPath();
  trace(context, xs, ys);
  context.stroke();
  context.strokeStyle = look.color;
  context.lineWidth = line;
  if (look.graticule) {
    context.shadowColor = look.color;
    context.shadowBlur = 4 * ratio;
  }
  context.beginPath();
  trace(context, xs, ys);
  context.stroke();
  context.shadowBlur = 0;
  context.shadowColor = "transparent";

  // The newest sample: a dot with a soft halo.
  context.fillStyle = look.color;
  context.beginPath();
  context.arc(xs[count - 1], ys[count - 1], line * 0.95, 0, Math.PI * 2);
  context.fill();
  context.globalAlpha = 0.28;
  context.beginPath();
  context.arc(xs[count - 1], ys[count - 1], line * 2.1, 0, Math.PI * 2);
  context.fill();
  context.globalAlpha = 1;
}
