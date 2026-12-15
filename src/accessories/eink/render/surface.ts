import { EINK_HEIGHT, EINK_WIDTH, compose, grayFromRgba, pack, type Dither } from "../frame";

/** Two grayscale layers the screens paint on: `ink` is thresholded, `art` is dithered. */
export interface Surface {
  ink: CanvasRenderingContext2D;
  art: CanvasRenderingContext2D;
  /** Set by anything that paints on `art`, so a text-only screen skips the dithering pass. */
  usesArt: boolean;
  width: number;
  height: number;
}

function layer(doc: Document, width: number, height: number, scale: number): CanvasRenderingContext2D {
  const canvas = doc.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) throw new Error("no 2d context");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, width, height);
  // Screens always draw in panel coordinates; a thumbnail is the same page scaled down.
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  ctx.fillStyle = "#000";
  ctx.strokeStyle = "#000";
  ctx.textBaseline = "alphabetic";
  return ctx;
}

export function createSurface(doc: Document = document, scale = 1): Surface {
  const width = Math.round(EINK_WIDTH * scale);
  const height = Math.round(EINK_HEIGHT * scale);
  return { ink: layer(doc, width, height, scale), art: layer(doc, width, height, scale), usesArt: false, width, height };
}

export function surfaceBits(surface: Surface, dither: Dither = "atkinson"): Uint8Array {
  const read = (ctx: CanvasRenderingContext2D) => grayFromRgba(ctx.getImageData(0, 0, surface.width, surface.height).data);
  return compose(read(surface.ink), surface.usesArt ? read(surface.art) : null, dither, surface.width, surface.height);
}

export function surfaceFrame(surface: Surface, dither: Dither = "atkinson"): Uint8Array {
  return pack(surfaceBits(surface, dither));
}

// Text --------------------------------------------------------------------------------------------

export type FontAt = (size: number) => string;

/** The largest size from `max` down to `min` at which `text` fits `width`; `min` if none does. */
export function fitSize(ctx: CanvasRenderingContext2D, text: string, font: FontAt, width: number, max: number, min: number): number {
  for (let size = max; size > min; size -= 1) {
    ctx.font = font(size);
    if (ctx.measureText(text).width <= width) return size;
  }
  ctx.font = font(min);
  return min;
}

/** Greedy wrap; a word longer than the line is cut with an ellipsis rather than overflowing. */
export function wrap(ctx: CanvasRenderingContext2D, text: string, width: number, maxLines = Infinity): string[] {
  const lines: string[] = [];
  let line = "";
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const next = line ? `${line} ${word}` : word;
    if (ctx.measureText(next).width <= width) {
      line = next;
      continue;
    }
    if (line) lines.push(line);
    line = ctx.measureText(word).width <= width ? word : ellipsize(ctx, word, width);
    if (lines.length >= maxLines) break;
  }
  if (line && lines.length < maxLines) lines.push(line);
  if (lines.length === maxLines && lines.join(" ").length < text.trim().length) {
    lines[maxLines - 1] = ellipsize(ctx, `${lines[maxLines - 1]}…`, width);
  }
  return lines.slice(0, maxLines);
}

export function ellipsize(ctx: CanvasRenderingContext2D, text: string, width: number): string {
  if (ctx.measureText(text).width <= width) return text;
  let cut = text.replace(/…$/, "");
  while (cut && ctx.measureText(`${cut}…`).width > width) cut = cut.slice(0, -1).trimEnd();
  return cut ? `${cut}…` : "";
}

export function text(ctx: CanvasRenderingContext2D, value: string, x: number, y: number, font: string,
  align: CanvasTextAlign = "left"): number {
  ctx.font = font;
  ctx.textAlign = align;
  ctx.fillText(value, x, y);
  return ctx.measureText(value).width;
}

export function rule(ctx: CanvasRenderingContext2D, x0: number, y: number, x1: number, weight = 1): void {
  ctx.fillRect(x0, Math.round(y), x1 - x0, weight);
}

// Images ------------------------------------------------------------------------------------------

/** Paints `image` to cover the box on the art layer, cropping what overflows around `focus` (0..1). */
export function cover(surface: Surface, image: CanvasImageSource & { width: number; height: number },
  x: number, y: number, w: number, h: number, focus: [number, number] = [0.5, 0.5]): void {
  const scale = Math.max(w / image.width, h / image.height);
  const sw = w / scale;
  const sh = h / scale;
  const sx = (image.width - sw) * focus[0];
  const sy = (image.height - sh) * focus[1];
  surface.art.drawImage(image, sx, sy, sw, sh, x, y, w, h);
  surface.usesArt = true;
}

/** Paints `image` whole inside the box, centred, leaving paper around it; returns where it landed. */
export function contain(surface: Surface, image: CanvasImageSource & { width: number; height: number },
  x: number, y: number, w: number, h: number): { x: number; y: number; w: number; h: number } {
  const scale = Math.min(w / image.width, h / image.height);
  const dw = image.width * scale;
  const dh = image.height * scale;
  const dx = x + (w - dw) / 2;
  const dy = y + (h - dh) / 2;
  surface.art.drawImage(image, dx, dy, dw, dh);
  surface.usesArt = true;
  return { x: dx, y: dy, w: dw, h: dh };
}

export function loadImage(src: string, doc: Document = document, timeoutMs = 5000): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = doc.createElement("img");
    const timer = setTimeout(() => {
      img.src = "";
      reject(new Error("image timeout"));
    }, timeoutMs);
    img.crossOrigin = "anonymous";
    img.onload = () => { clearTimeout(timer); resolve(img); };
    img.onerror = () => { clearTimeout(timer); reject(new Error("image failed")); };
    img.src = src;
  });
}
