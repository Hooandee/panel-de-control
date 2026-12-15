import { describe, expect, it } from "vitest";

import type { EInkBlock } from "../../api";
import { paintDesign } from "./composer";
import { CELL_H, CELL_W } from "./designGrid";
import type { Surface } from "./render/surface";
import type { InkContext } from "./screens";

interface Call {
  fn: string;
  args: unknown[];
  layer?: "ink" | "art";
}

// Canvas has no renderer under the test DOM: this records what each piece asks the context to draw.
function recorder(calls: Call[], layer: "ink" | "art" = "ink"): CanvasRenderingContext2D {
  const state: Record<string, unknown> = {
    canvas: { width: 648, height: 480 }, font: "", fillStyle: "", strokeStyle: "", lineWidth: 1,
    textAlign: "left", textBaseline: "alphabetic", lineCap: "butt",
  };
  return new Proxy(state, {
    get: (target, key) => (key in target ? target[key as string] : (...args: unknown[]) => {
      calls.push({ fn: String(key), args, layer });
      if (key === "measureText") return { width: String(args[0] ?? "").length * 7 };
      if (String(key).startsWith("create")) return { addColorStop: () => undefined };
      return undefined;
    }),
    set: (target, key, value) => { target[key as string] = value; return true; },
  }) as unknown as CanvasRenderingContext2D;
}

function surface(calls: Call[]): Surface {
  return { ink: recorder(calls, "ink"), art: recorder(calls, "art"), usesArt: false, width: 648, height: 480 };
}

const image = { width: 600, height: 900 } as unknown as HTMLImageElement;

const full: InkContext = {
  now: new Date(2026, 11, 15, 21, 30),
  locale: "es",
  t: (key) => key,
  idle: false,
  persona: "Hooandee",
  city: "Madrid",
  weather: { temp: 8.4, code: 61, day: false, high: 12, low: 3 },
  game: { appid: "1", name: "Silent Hill 2", startedAt: Date.now() - 3600_000 },
  lastGame: { appid: "1", name: "Silent Hill 2", minutes: 400, minutesTwoWeeks: 120, lastPlayed: Date.now() },
  recent: [{ appid: "1", name: "Silent Hill 2", minutes: 400, minutesTwoWeeks: 120, lastPlayed: Date.now() }],
  news: [],
  friends: { online: 7, playing: 3, games: [] },
  achievements: { done: 4, total: 30, next: [], recent: [] },
  unlocked: null,
  screenshot: { appid: "1", url: "", createdAt: Date.now(), width: 1920, height: 1080 },
  forgotten: { appid: "2", name: "Hollow Knight", minutes: 90, minutesTwoWeeks: 0, lastPlayed: 0, never: true },
  images: { cover: image, screenshot: image, forgotten: image },
  bonsai: { seed: 7, plantedAt: Date.now() - 86_400_000, hours: 40 },
  edition: "evening",
  design: null,
  style: "editorial",
  face: "round",
};

const bare: InkContext = {
  ...full, weather: null, city: null, game: null, lastGame: null, recent: [], achievements: null,
  screenshot: null, forgotten: null, images: {}, friends: { online: 0, playing: 0, games: [] },
};

const TYPES: EInkBlock["type"][] = ["text", "clock", "date", "weather", "cover", "title", "stats", "photo",
  "bonsai", "friends", "fortnight", "forgotten", "line", "frame"];

const PAINTS = new Set(["fillText", "fillRect", "strokeRect", "drawImage", "fill", "stroke"]);
const paint = (calls: Call[]) => calls.filter((call) => PAINTS.has(call.fn));

function draw(context: InkContext, blocks: EInkBlock[]): Call[] {
  const calls: Call[] = [];
  paintDesign(surface(calls), context, { id: "00000001", name: "test", blocks });
  return calls;
}

describe("a design on the faceplate", () => {
  it.each(TYPES)("draws a %s piece, with its data and without it", (type) => {
    const block: EInkBlock = { type, x: 2, y: 2, w: 10, h: 8, text: "Hola", font: "serif", size: "fit", align: "left" };
    expect(paint(draw(full, [block])).length).toBeGreaterThan(0);
    expect(paint(draw(bare, [block])).length).toBeGreaterThan(0);
  });

  it("clips both layers to the piece's own cells, and leaves neither of them open", () => {
    // The bonsai shades on the art layer and draws well outside the box it is given.
    const calls = draw(full, [{ type: "bonsai", x: 3, y: 4, w: 6, h: 3 }, { type: "clock", x: 0, y: 0, w: 4, h: 2 }]);
    for (const layer of ["ink", "art"] as const) {
      const mine = calls.filter((call) => call.layer === layer);
      expect(mine.filter((call) => call.fn === "clip")).toHaveLength(2);
      expect(mine.filter((call) => call.fn === "save")).toHaveLength(2);
      expect(mine.filter((call) => call.fn === "restore")).toHaveLength(2);
      expect(mine.find((call) => call.fn === "rect")?.args).toEqual([3 * CELL_W, 4 * CELL_H, 6 * CELL_W, 3 * CELL_H]);
    }
  });

  it("gives each screenshot piece the picture its own source points at", () => {
    const latest = { width: 16, height: 9 } as unknown as HTMLImageElement;
    const rotating = { width: 16, height: 9 } as unknown as HTMLImageElement;
    const calls = draw({ ...full, images: { photos: { last: latest, rotate: rotating } } }, [
      { type: "photo", x: 0, y: 0, w: 12, h: 10, source: "last" },
      { type: "photo", x: 12, y: 0, w: 12, h: 10, source: "rotate" },
    ]);
    const drawn = calls.filter((call) => call.fn === "drawImage").map((call) => call.args[0]);
    expect(drawn).toEqual([latest, rotating]);
  });

  it("draws a line along the piece: flat when it is wide, upright when it is tall", () => {
    const flat = draw(full, [{ type: "line", x: 0, y: 0, w: 8, h: 1 }]).find((call) => call.fn === "fillRect");
    const upright = draw(full, [{ type: "line", x: 0, y: 0, w: 1, h: 8 }]).find((call) => call.fn === "fillRect");
    expect(flat?.args[2]).toBe(8 * CELL_W - 4);
    expect(flat?.args[3]).toBe(2);
    expect(upright?.args[2]).toBe(2);
    expect(upright?.args[3]).toBe(8 * CELL_H - 4);
  });

  it("writes where the piece says: left, centred or right of its own box", () => {
    const at = (align: EInkBlock["align"]) => draw(full, [{ type: "text", x: 4, y: 0, w: 10, h: 2, text: "Hola", align, size: "m" }])
      .find((call) => call.fn === "fillText")?.args as [string, number, number];
    expect(at("left")[1]).toBe(4 * CELL_W + 6);
    expect(at("center")[1]).toBe(4 * CELL_W + (10 * CELL_W) / 2);
    expect(at("right")[1]).toBe(14 * CELL_W - 6);
  });

  it("puts the word under the number of friends when it does not fit beside it", () => {
    const words = (blocks: EInkBlock[]) => draw(full, blocks)
      .filter((call) => call.fn === "fillText")
      .map((call) => call.args as [string, number, number]);
    const wide = words([{ type: "friends", x: 0, y: 0, w: 14, h: 5 }]);
    const narrow = words([{ type: "friends", x: 0, y: 0, w: 4, h: 5 }]);
    expect(wide[1][1]).toBeGreaterThan(wide[0][1]);
    expect(wide[1][2]).toBe(wide[0][2]);
    expect(narrow[1][1]).toBe(narrow[0][1]);
    expect(narrow[1][2]).toBeGreaterThan(narrow[0][2]);
    // Whatever the shape, nothing is written past the piece.
    for (const [, x] of narrow) expect(x).toBeLessThan(4 * CELL_W);
  });

  it("says so on an empty page instead of leaving the panel blank", () => {
    const calls: Call[] = [];
    paintDesign(surface(calls), full, { id: "00000001", name: "", blocks: [] });
    expect(calls.filter((call) => call.fn === "fillText")[0]?.args[0]).toBe("eink.design.empty");
  });
});
