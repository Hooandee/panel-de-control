import { describe, expect, it } from "vitest";

import { FONT_KEYS, INK_FAMILY } from "../render/fonts";
import { effectiveStyle, surpriseStyle } from "./choose";
import { digitRuns } from "./kit";
import { STYLES, styleFonts } from "./index";
import { PAGE_IDS, STANDBY_FACES, STYLE_IDS, type StyleId } from "./types";

describe("the look a page is painted in", () => {
  it("changes with the rotation and never wears the same clothes twice in a row", () => {
    const worn = Array.from({ length: 40 }, (_, slot) => surpriseStyle(slot));
    worn.forEach((style, i) => {
      expect(STYLE_IDS).toContain(style);
      if (i > 0) expect(style).not.toBe(worn[i - 1]);
    });
    // Every look gets its turn before any of them comes back.
    expect(new Set(worn.slice(0, STYLE_IDS.length)).size).toBe(STYLE_IDS.length);
  });

  it("gives the same answer every time it is asked about the same slot", () => {
    expect(surpriseStyle(12)).toBe(surpriseStyle(12));
    // A slot from before the epoch, or a fractional one, still names a look.
    expect(STYLE_IDS).toContain(surpriseStyle(-3));
    expect(surpriseStyle(4.7)).toBe(surpriseStyle(4));
  });

  it("lets a page keep a look of its own, over the one chosen for everything", () => {
    const prefs = { style: "swiss" as const, styles: { clock: "retro" as StyleId } };
    expect(effectiveStyle(prefs, "clock", 3)).toBe("retro");
    expect(effectiveStyle(prefs, "weather", 3)).toBe("swiss");
    expect(effectiveStyle({ style: "surprise", styles: { clock: "retro" } }, "clock", 3)).toBe("retro");
    expect(effectiveStyle({ style: "surprise" }, "weather", 3)).toBe(surpriseStyle(3));
    // The sleeping picture wears whatever the panel is wearing; it is not a page you can pin.
    expect(effectiveStyle({ style: "poster", styles: { clock: "retro" } }, "sleep", 3)).toBe("poster");
  });

  it("ignores a look that is not one, however it got into the settings", () => {
    const prefs = { style: "nope", styles: { clock: "also nope" } } as unknown as Parameters<typeof effectiveStyle>[0];
    expect(effectiveStyle(prefs, "clock", 5)).toBe(surpriseStyle(5));
  });
});

describe("a figure and the words beside it", () => {
  const show = (value: string) => digitRuns(value).map((run) => `${run.digits ? "#" : "·"}${run.text}`).join(" ");

  it("gives the seven-segment face the figures and nobody else the rest", () => {
    expect(show("68,8 h"), "a decimal comma is a point on a readout, not a hole in the number").toBe("#68.8 ·h");
    expect(show("74 h")).toBe("#74 ·h");
    expect(show("8°")).toBe("#8 ·°");
    expect(show("20:47")).toBe("#20:47");
    expect(show("1 h 23 min")).toBe("#1 ·h #23 ·min");
    expect(show("02:35 PM")).toBe("#02:35 ·PM");
    expect(show("45%")).toBe("#45 ·%");
    expect(show("Día 24")).toBe("·Día #24");
  });

  it("never hands the segments a mark the shipped face cannot draw", () => {
    // Checked against the file itself: DSEG7 Classic draws 0-9 : . - and falls back for , + / %.
    const drawable = /^[0-9:.-]+$/;
    for (const value of ["68,8 h", "1.234,5", "45%", "3/78", "20:47", "-4°", "12° 3°"]) {
      for (const run of digitRuns(value)) {
        if (run.digits) expect(run.text, `${value} → ${run.text}`).toMatch(drawable);
      }
    }
  });

  it("says whether the words were written apart from the figure, so a degree hugs and a unit breathes", () => {
    expect(digitRuns("8°").map((run) => run.apart)).toEqual([false, false]);
    expect(digitRuns("74 h").map((run) => run.apart)).toEqual([false, true]);
  });
});

describe("what every look brings with it", () => {
  it("paints every page", () => {
    for (const id of STYLE_IDS) {
      for (const page of PAGE_IDS) expect(typeof STYLES[id].pages[page]).toBe("function");
    }
  });

  it("asks for the faces it writes with and no others", () => {
    const expected: Record<StyleId, readonly string[]> = {
      standby: ["unbounded", "inter"],
      negative: ["archivo", "inter"],
      swiss: ["grotesk", "inter"],
      poster: ["shoulders", "instrument", "inter"],
      retro: ["silkscreen", "vt323", "dseg", "doto"],
      playful: ["fredoka"],
      editorial: ["literata", "bodoni", "inter"],
    };
    for (const id of STYLE_IDS) {
      const keys = styleFonts(id, "round");
      expect(keys).toEqual(expected[id]);
      expect(keys.length).toBeGreaterThan(0);
      for (const key of keys) expect(FONT_KEYS).toContain(key);
    }
  });

  it("changes the faces the Standby look loads with its clock face, loading one of them at a time", () => {
    const perFace = STANDBY_FACES.map((face) => styleFonts("standby", face));
    expect(perFace).toEqual([["unbounded", "inter"], ["shoulders", "inter"], ["instrument", "inter"], ["dseg", "inter"]]);
    // The whole set is never loaded for one page: four faces exist, each page asks for one of them.
    for (const keys of perFace) expect(keys.length).toBe(2);
  });

  it("names a real family for every face it can ask for", () => {
    for (const key of FONT_KEYS) expect(INK_FAMILY[key]).toMatch(/^'PdcInk /);
  });
});
