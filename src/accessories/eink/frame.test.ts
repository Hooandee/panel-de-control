import { describe, expect, it } from "vitest";
import { EINK_FRAME_BYTES, EINK_HEIGHT, EINK_WIDTH, autocontrast, compose, digest, dither, grayFromRgba, pack, toBase64, unpack } from "./frame";

const N = EINK_WIDTH * EINK_HEIGHT;

describe("e-ink frames", () => {
  it("packs MSB first with white as a set bit, like the panel expects", () => {
    const bits = new Uint8Array(N);
    bits[0] = 1; // top-left white
    bits[9] = 1; // second byte, second bit
    const frame = pack(bits);
    expect(frame.length).toBe(EINK_FRAME_BYTES);
    expect([frame[0], frame[1]]).toEqual([0x80, 0x40]);
    expect(unpack(frame)).toEqual(bits);
  });

  it("keeps a mid gray at about half ink and never touches pure black or white", () => {
    for (const mode of ["atkinson", "floyd"] as const) {
      const ratio = (v: number) => dither(new Uint8Array(64 * 64).fill(v), 64, 64, mode).reduce((a, b) => a + b, 0) / 4096;
      expect(ratio(0)).toBe(0);
      expect(ratio(255)).toBe(1);
      expect(Math.abs(ratio(128) - 0.5)).toBeLessThan(0.08);
    }
  });

  it("draws ink over dithered art so text stays crisp on a photo", () => {
    const ink = new Uint8Array(N).fill(255);
    ink[5] = 0;
    const art = new Uint8Array(N).fill(255);
    const bits = compose(ink, art);
    expect(bits[5]).toBe(0);
    expect(bits[6]).toBe(1);
  });

  it("treats transparent pixels as paper", () => {
    expect(Array.from(grayFromRgba(new Uint8Array([0, 0, 0, 0, 0, 0, 0, 255])))).toEqual([255, 0]);
  });

  it("matches the backend's digest and base64", async () => {
    const frame = new Uint8Array(EINK_FRAME_BYTES);
    // hashlib.sha1(bytes(38880)).hexdigest()
    expect(await digest(frame)).toBe("9001d92ad3d8edd68bbb0d5aa5e24d8e4addfb17");
    expect(atob(toBase64(frame)).length).toBe(EINK_FRAME_BYTES);
  });

  it("stretches a murky picture to full range and leaves paper and flat art alone", () => {
    const murky = new Uint8Array(1000).map((_, i) => 60 + (i % 80));
    const out = autocontrast(murky);
    expect(Math.min(...out)).toBe(0);
    expect(Math.max(...out)).toBe(255);
    expect(autocontrast(new Uint8Array(1000).fill(255))[0]).toBe(255);
    const flat = new Uint8Array(1000).fill(128);
    expect(autocontrast(flat)).toBe(flat);
  });
});
