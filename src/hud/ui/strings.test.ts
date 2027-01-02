import { describe, expect, it } from "vitest";

import { HUD_EDITOR_STRINGS } from "./editor/strings";
import { HUD_V2_STRINGS as BASE } from "./strings";

const HUD_V2_STRINGS = Object.fromEntries(Object.entries(BASE).map(([lang, table]) => [lang, { ...table, ...HUD_EDITOR_STRINGS[lang as keyof typeof BASE] }])) as typeof BASE;

describe("custom HUD copy", () => {
  const languages = Object.keys(HUD_V2_STRINGS) as (keyof typeof HUD_V2_STRINGS)[];
  const keys = Object.keys(HUD_V2_STRINGS.es).sort();

  it("covers all supported languages with the same keys", () => {
    expect(languages.sort()).toEqual(["de", "en", "es", "fr", "it", "pt-BR", "zh-TW"]);
    for (const lang of languages) expect(Object.keys(HUD_V2_STRINGS[lang]).sort()).toEqual(keys);
  });
});
