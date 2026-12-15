import { describe, expect, it, vi } from "vitest";

vi.mock("../../steam/screenshots", () => ({ STAGE_WIDTH: 1280, listShots: async () => [], loadShot: async () => null }));
vi.mock("../../../api", () => ({ getUiPrefs: async () => ({}), setUiPrefs: async () => true }));

import { nextBackground, parseChoice, resolveBackground, type BgChoice } from "./previewBackground";

const shots = [{ id: "1/570/new.jpg", appid: 570, mtime: 2 }, { id: "1/730/old.jpg", appid: 730, mtime: 1 }];
const games = [{ appid: 10, name: "A", lastPlayed: 5 }, { appid: 20, name: "B", lastPlayed: 1 }];

describe("preview background", () => {
  it("defaults to the newest screenshot, then the running game, then the last played, then dark", () => {
    expect(resolveBackground("auto", shots, games, 20)).toEqual({ kind: "shot", id: "1/570/new.jpg", appid: 570 });
    expect(resolveBackground("auto", [], games, 20)).toEqual({ kind: "art", appid: 20 });
    expect(resolveBackground("auto", [], games, null)).toEqual({ kind: "art", appid: 10 });
    expect(resolveBackground("auto", [], [], null)).toEqual({ kind: "dark" });
  });

  it("keeps a pick that still exists and falls back when it is gone", () => {
    expect(resolveBackground("shot:1/730/old.jpg", shots, games, null)).toEqual({ kind: "shot", id: "1/730/old.jpg", appid: 730 });
    expect(resolveBackground("shot:1/9/gone.jpg", shots, games, null)).toEqual({ kind: "shot", id: "1/570/new.jpg", appid: 570 });
    expect(resolveBackground("art:20", shots, games, null)).toEqual({ kind: "art", appid: 20 });
    expect(resolveBackground("bright", shots, games, null)).toEqual({ kind: "bright" });
  });

  it("reads only well-formed stored choices", () => {
    expect(parseChoice("shot:1/570/a.jpg")).toBe("shot:1/570/a.jpg");
    expect(parseChoice("art:12")).toBe("art:12");
    expect(parseChoice("dark")).toBe("dark");
    expect(parseChoice("shot:../x")).toBe("auto");
    expect(parseChoice(null)).toBe("auto");
  });
});

describe("nextBackground", () => {
  it("steps through screenshots, library art and the two scenes, then wraps", () => {
    const seen: string[] = [];
    let choice: BgChoice = "auto";
    for (let i = 0; i < 7; i++) {
      choice = nextBackground(choice, resolveBackground(choice, shots, games, null), shots, games);
      seen.push(choice);
    }
    expect(seen).toEqual(["shot:1/730/old.jpg", "art:10", "art:20", "dark", "bright", "shot:1/570/new.jpg", "shot:1/730/old.jpg"]);
  });

  it("steps to another game rather than through every screenshot of one", () => {
    const many = [{ id: "1/570/c.jpg", appid: 570, mtime: 3 }, { id: "1/570/b.jpg", appid: 570, mtime: 2 }, { id: "1/730/a.jpg", appid: 730, mtime: 1 }];
    expect(nextBackground("auto", resolveBackground("auto", many, [], null), many, [])).toBe("shot:1/730/a.jpg");
    // A screenshot picked in the picker that is not a game's newest still moves on to the next game.
    expect(nextBackground("shot:1/570/b.jpg", resolveBackground("shot:1/570/b.jpg", many, [], null), many, [])).toBe("shot:1/730/a.jpg");
  });
});
