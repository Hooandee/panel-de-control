import { describe, expect, it } from "vitest";

import { HUD_EDITOR_STRINGS } from "./editor/strings";
import { HUD_V2_STRINGS as BASE } from "./strings";

const HUD_V2_STRINGS = Object.fromEntries(Object.entries(BASE).map(([lang, table]) => [lang, { ...table, ...HUD_EDITOR_STRINGS[lang as keyof typeof BASE] }])) as typeof BASE;

describe("custom HUD copy", () => {
  const languages = Object.keys(HUD_V2_STRINGS) as (keyof typeof HUD_V2_STRINGS)[];
  const keys = Object.keys(HUD_V2_STRINGS.es).sort();

  it("covers the six languages with the same keys", () => {
    expect(languages.sort()).toEqual(["de", "en", "es", "fr", "it", "pt-BR"]);
    for (const lang of languages) expect(Object.keys(HUD_V2_STRINGS[lang]).sort()).toEqual(keys);
  });

  it("keeps the house style", () => {
    for (const lang of languages) {
      for (const text of Object.values(HUD_V2_STRINGS[lang])) {
        expect(text.trim()).not.toBe("");
        expect(text).not.toContain("·");
        expect(text).not.toMatch(/\bnosotros\b|\bwe\b/i);
      }
      expect(HUD_V2_STRINGS[lang]["hud2.mode.v2"]).toBe("Panel de Control");
    }
  });
});
