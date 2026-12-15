import { describe, expect, it } from "vitest";

import { countKey, EINK_STRINGS } from "./strings";

type Globber = { glob: (pattern: string, options: Record<string, unknown>) => Record<string, string> };
const SOURCES = (import.meta as unknown as Globber).glob("./**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true });

const LANGS = Object.entries(EINK_STRINGS) as [string, Record<string, string>][];
/** A language keeps only what it says differently; anything else falls back to English, as i18n does. */
const base = EINK_STRINGS.en as Record<string, string>;
const says = (catalogue: Record<string, string>, key: string): string | undefined => catalogue[key] ?? base[key];

/** Every line of the faceplate that is a count, as the painters ask for it. */
const counted = (): string[] => {
  const keys = new Set<string>();
  for (const [path, source] of Object.entries(SOURCES)) {
    if (/\.test\.tsx?$/.test(path)) continue;
    for (const [, key] of source.matchAll(/countKey\("([^"]+)"/g)) keys.add(key);
  }
  return [...keys].sort();
};

describe("the words a count is given", () => {
  it("asks for the other wording when there is only one of something", () => {
    expect(countKey("eink.paper.friends", 4)).toBe("eink.paper.friends");
    expect(countKey("eink.paper.friends", 1)).toBe("eink.paper.friends.one");
    expect(countKey("eink.paper.friends", 0)).toBe("eink.paper.friends");
  });

  it("has both wordings, in every language, for every count the plate prints", () => {
    const keys = counted();
    expect(keys.length, "the painters do count things").toBeGreaterThan(6);
    for (const key of keys) {
      for (const [lang, catalogue] of LANGS) {
        expect(says(catalogue, key), `${lang} says ${key}`).toBeTruthy();
        // A language that has the many must have the one as well: otherwise it would borrow the
        // English singular in the middle of its own page.
        expect(says(catalogue, `${key}.one`), `${lang} says ${key}.one`).toBeTruthy();
        if (catalogue[key]) expect(catalogue[`${key}.one`], `${lang} has its own ${key}.one`).toBeTruthy();
      }
    }
  });

  it("says one friend in Spanish and one in German, each as that language does", () => {
    const es = EINK_STRINGS.es as Record<string, string>;
    const de = EINK_STRINGS.de as Record<string, string>;
    expect(es["eink.paper.friends.one"]).toBe("1 amigo jugando");
    expect(de["eink.paper.friends.one"]).toBe("1 Freund spielt");
  });
});

describe("what the achievements page says when it lists nothing", () => {
  it("tells a game without achievements from one whose achievements are all done", () => {
    for (const [lang, catalogue] of LANGS) {
      const none = says(catalogue, "eink.ach.none");
      const all = says(catalogue, "eink.ach.all");
      expect(none, `${lang} says there are none`).toBeTruthy();
      expect(all, `${lang} says they are all done`).toBeTruthy();
      expect(none, `${lang} does not say the same thing twice`).not.toBe(all);
    }
  });
});

describe("the fortnight Steam counts", () => {
  it("is two weeks on the page, in every language", () => {
    for (const [lang, catalogue] of LANGS) {
      const week = says(catalogue, "eink.paper.week") ?? "";
      expect(week, `${lang} counts a fortnight`).toMatch(/2/);
      expect(week, `${lang} does not count fifteen days`).not.toMatch(/15/);
    }
  });
});
