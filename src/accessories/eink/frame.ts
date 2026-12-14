// Frames for the JSAUX E-INK faceplate: 648x480, 1 bit per pixel, row-major, MSB first, bit set = white.
// Screens are drawn on two grayscale layers: `ink` (text and strokes, thresholded so they stay crisp)
// and `art` (photos, covers, shading, dithered so gray survives on a black-and-white panel).

export const EINK_WIDTH = 648;
export const EINK_HEIGHT = 480;
export const EINK_STRIDE = EINK_WIDTH / 8;
export const EINK_FRAME_BYTES = EINK_STRIDE * EINK_HEIGHT;

export type Dither = "atkinson" | "floyd" | "threshold";

const INK_THRESHOLD = 200;

/** Luma (0 black .. 255 white) of RGBA pixels, transparent pixels counting as white paper. */
export function grayFromRgba(rgba: Uint8ClampedArray | Uint8Array): Uint8Array {
  const out = new Uint8Array(rgba.length / 4);
  for (let i = 0, p = 0; i < out.length; i++, p += 4) {
    const a = rgba[p + 3] / 255;
    const luma = 0.299 * rgba[p] + 0.587 * rgba[p + 1] + 0.114 * rgba[p + 2];
    out[i] = Math.round(luma * a + 255 * (1 - a));
  }
  return out;
}

/** 1 = white, 0 = black. */
export function dither(gray: Uint8Array, width: number, height: number, mode: Dither): Uint8Array {
  const out = new Uint8Array(width * height);
  if (mode === "threshold") {
    for (let i = 0; i < out.length; i++) out[i] = gray[i] >= INK_THRESHOLD ? 1 : 0;
    return out;
  }
  const err = new Float32Array(gray);
  // Atkinson diffuses only 6/8 of the error: highlights and shadows stay clean, like a Mac classic.
  const taps: [number, number, number][] = mode === "atkinson"
    ? [[1, 0, 1 / 8], [2, 0, 1 / 8], [-1, 1, 1 / 8], [0, 1, 1 / 8], [1, 1, 1 / 8], [0, 2, 1 / 8]]
    : [[1, 0, 7 / 16], [-1, 1, 3 / 16], [0, 1, 5 / 16], [1, 1, 1 / 16]];
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = y * width + x;
      const white = err[i] >= 128;
      out[i] = white ? 1 : 0;
      const e = err[i] - (white ? 255 : 0);
      for (const [dx, dy, w] of taps) {
        const nx = x + dx;
        const ny = y + dy;
        if (nx >= 0 && nx < width && ny < height) err[ny * width + nx] += e * w;
      }
    }
  }
  return out;
}

/**
 * Stretches the tones between the 1st and 99th percentile over the full range of the drawn area
 * (pure paper is left out of the count): dark screenshots and covers otherwise dither into mud.
 */
export function autocontrast(gray: Uint8Array, cut = 0.01): Uint8Array {
  const histogram = new Uint32Array(256);
  let total = 0;
  for (const v of gray) if (v < 255) { histogram[v] += 1; total += 1; }
  if (total < 64) return gray;
  const edge = (fromTop: boolean) => {
    let seen = 0;
    for (let i = 0; i < 256; i++) {
      const v = fromTop ? 254 - i : i;
      if (v < 0) break;
      seen += histogram[v];
      if (seen > total * cut) return v;
    }
    return fromTop ? 254 : 0;
  };
  const low = edge(false);
  const high = edge(true);
  if (high - low < 16) return gray;
  const out = new Uint8Array(gray.length);
  const scale = 255 / (high - low);
  for (let i = 0; i < gray.length; i++) {
    const v = gray[i];
    out[i] = v === 255 ? 255 : Math.max(0, Math.min(255, Math.round((v - low) * scale)));
  }
  return out;
}

/** Art dithered, ink drawn on top: wherever the ink layer is dark the pixel is black. */
export function compose(ink: Uint8Array, art: Uint8Array | null, mode: Dither = "atkinson",
  width = EINK_WIDTH, height = EINK_HEIGHT): Uint8Array {
  const bits = art ? dither(autocontrast(art), width, height, mode) : new Uint8Array(ink.length).fill(1);
  for (let i = 0; i < bits.length; i++) if (ink[i] < INK_THRESHOLD) bits[i] = 0;
  return bits;
}

export function pack(bits: Uint8Array): Uint8Array {
  if (bits.length !== EINK_WIDTH * EINK_HEIGHT) throw new Error(`expected ${EINK_WIDTH}x${EINK_HEIGHT} pixels`);
  const out = new Uint8Array(EINK_FRAME_BYTES);
  for (let i = 0; i < bits.length; i++) if (bits[i]) out[i >> 3] |= 0x80 >> (i & 7);
  return out;
}

export function unpack(frame: Uint8Array): Uint8Array {
  const bits = new Uint8Array(EINK_WIDTH * EINK_HEIGHT);
  for (let i = 0; i < bits.length; i++) bits[i] = (frame[i >> 3] >> (7 - (i & 7))) & 1;
  return bits;
}

export function toBase64(frame: Uint8Array): string {
  let s = "";
  for (let i = 0; i < frame.length; i += 0x8000) s += String.fromCharCode(...frame.subarray(i, i + 0x8000));
  return btoa(s);
}

/** Same digest the backend reports as `shown`, so the UI can tell whether its frame is on the panel. */
export async function digest(frame: Uint8Array): Promise<string> {
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-1", new Uint8Array(frame)));
  return Array.from(hash, (b) => b.toString(16).padStart(2, "0")).join("");
}
