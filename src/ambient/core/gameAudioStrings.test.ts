import { expect, it } from "vitest";

import { AMBIENT_STRINGS } from "../ui/strings";
import { GAME_AUDIO_SOURCES } from "./gameAudio";

it("keeps dynamic game audio choices and pack counts usable in every language", () => {
  for (const [locale, strings] of Object.entries(AMBIENT_STRINGS)) {
    for (const source of GAME_AUDIO_SOURCES) {
      expect(strings[`ambient.game.audio.${source}`], locale).toBeTruthy();
      expect(strings[`ambient.game.audio.${source}.desc`], locale).toBeTruthy();
    }
    for (const end of ["music", "soundtrack", "loop"]) {
      expect(strings[`ambient.jingles.${end}`], locale).toBeTruthy();
    }
    expect(strings["ambient.jingles.count"], locale).toContain("{n}");
  }
});
