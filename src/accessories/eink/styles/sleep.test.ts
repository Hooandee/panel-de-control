import { describe, expect, it } from "vitest";

import type { Surface } from "../render/surface";
import type { InkContext } from "../screens";
import { STYLES } from "./index";
import { STYLE_IDS } from "./types";

interface Call { fn: string; args: unknown[] }

// Canvas has no renderer under the test DOM: this records what a page asks the context to draw.
function recorder(calls: Call[]): CanvasRenderingContext2D {
  const state: Record<string, unknown> = {
    canvas: { width: 648, height: 480 }, font: "", fillStyle: "#000", strokeStyle: "#000", lineWidth: 1,
    textAlign: "left", textBaseline: "alphabetic", lineCap: "butt",
  };
  return new Proxy(state, {
    get: (target, key) => (key in target ? target[key as string] : (...args: unknown[]) => {
      calls.push({ fn: String(key), args });
      if (key === "measureText") return { width: String(args[0] ?? "").length * 7, actualBoundingBoxAscent: 10, actualBoundingBoxDescent: 2 };
      if (String(key).startsWith("create")) return { addColorStop: () => undefined };
      return undefined;
    }),
    set: (target, key, value) => { target[key as string] = value; return true; },
  }) as unknown as CanvasRenderingContext2D;
}

const surface = (calls: Call[]): Surface =>
  ({ ink: recorder(calls), art: recorder(calls), usesArt: false, width: 648, height: 480 });

const context = (): InkContext => ({
  now: new Date(2026, 11, 14, 20, 47),
  locale: "es",
  t: (key) => key,
  idle: true,
  persona: "Hooandee",
  city: "Madrid",
  weather: { temp: 8, code: 2, day: false, high: 12, low: 3 },
  game: null,
  lastGame: { appid: "1", name: "Stardew Valley", minutes: 600, minutesTwoWeeks: 120, lastPlayed: 0 },
  recent: [{ appid: "1", name: "Stardew Valley", minutes: 600, minutesTwoWeeks: 120, lastPlayed: 0 }],
  news: [],
  friends: { online: 3, playing: 1, games: [] },
  achievements: null,
  unlocked: null,
  screenshot: null,
  forgotten: null,
  images: {},
  bonsai: { seed: 7, plantedAt: new Date(2026, 10, 20).getTime(), hours: 40 },
  edition: "evening",
  design: null,
  style: "editorial",
  face: "round",
});

const written = (calls: Call[]) => calls.filter((call) => call.fn === "fillText").map((call) => String(call.args[0]));

describe("the picture left on the panel for the night", () => {
  it("is the tree in every look, and never an hour that will be wrong by morning", () => {
    for (const id of STYLE_IDS) {
      const calls: Call[] = [];
      STYLES[id].pages.sleep(surface(calls), { ...context(), style: id });
      const words = written(calls);
      // Capitals are drawn letter by letter to space them out, so the page is read back unspaced.
      expect(words.join("").toLowerCase(), `${id} says it is resting`).toContain("eink.sleep.title");
      expect(words.some((word) => /\d{1,2}[:.]\d{2}/.test(word)), `${id} shows no clock`).toBe(false);
      // The tree is drawn, not written: its foliage goes down as arcs on the art layer.
      expect(calls.some((call) => call.fn === "arc" || call.fn === "bezierCurveTo"), `${id} plants the tree`).toBe(true);
    }
  });
});
