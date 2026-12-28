import { describe, expect, it } from "vitest";

import { chooseBackground, homeArtMode } from "./gameArtBlend";

describe("game art blend", () => {
  it("per-game background wins in every mode", () => {
    for (const mode of ["mine", "blend", "game"] as const) {
      expect(chooseBackground(mode, "local:a", "730", { "730": "local:cs" })).toEqual({ mediaRef: "local:cs", nativeArt: "hide" });
    }
  });

  it("mine hides Steam's game art and blend dims it", () => {
    expect(chooseBackground("mine", "local:a", "730", {})).toEqual({ mediaRef: "local:a", nativeArt: "hide" });
    expect(chooseBackground("blend", "local:a", "730", {})).toEqual({ mediaRef: "local:a", nativeArt: "blend" });
  });

  it("never blends another game's library art over the selected game (PDC-H23J)", () => {
    expect(chooseBackground("blend", "steam:379720", "730", {})).toEqual({ mediaRef: "steam:379720", nativeArt: "hide" });
  });

  it("follows the selected game on Home instead of leaving a random library picture (PDC-BEPM)", () => {
    const background = { gameArt: "blend" as const, pinned: "", selectedRefs: [] as string[] };
    expect(homeArtMode(background, "steam:379720")).toBe("game");
    expect(homeArtMode(background, "local:a")).toBe("blend");
    expect(homeArtMode({ ...background, pinned: "steam:379720" }, "steam:379720")).toBe("blend");
    expect(homeArtMode({ ...background, selectedRefs: ["steam:379720", "steam:730"] }, "steam:379720")).toBe("blend");
    expect(homeArtMode({ ...background, gameArt: "mine" }, "steam:379720")).toBe("mine");
  });

  it("game mode and empty rotation keep Steam native", () => {
    expect(chooseBackground("game", "local:a", null, {})).toEqual({ mediaRef: null, nativeArt: "show" });
    expect(chooseBackground("mine", null, null, {}).nativeArt).toBe("show");
  });
});
