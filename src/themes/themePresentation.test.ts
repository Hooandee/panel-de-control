import { describe, expect, it } from "vitest";

import { SUPPORTED_LANGUAGES } from "../i18n/languages";
import { themeCoverFor, themeDescriptionFor, themeTaglineFor, themeTaglineWraps } from "./themePresentation";
import type { PublishedThemeRelease } from "./remotePublication";

function release(catalogId: string, cssLoaderName: string): PublishedThemeRelease {
  return {
    catalogId,
    cssLoaderName,
    description: { es: "Descripción publicada.", en: "Published description.", it: "Descrizione pubblicata." },
  } as PublishedThemeRelease;
}

describe("themeCoverFor", () => {
  it("gives each Hooandee theme its own cover", () => {
    const gallery = themeCoverFor(release("hooandee-gallery", "Hooandee Gallery"));
    const atlas = themeCoverFor(release("hooandee-luminous-atlas", "Hooandee Luminous Atlas"));
    const eclipse = themeCoverFor(release("hooandee-eclipse", "Hooandee Eclipse"));
    const vida = themeCoverFor(release("hooandee-vida", "Hooandee Vida"));
    const cromo = themeCoverFor(release("hooandee-cromo", "Hooandee Cromo"));
    const crossbar = themeCoverFor(release("hooandee-crossbar", "Hooandee Crossbar"));
    const blades = themeCoverFor(release("hooandee-blades", "Hooandee Blades"));

    expect(gallery).toBeTruthy();
    expect(atlas).toBeTruthy();
    expect(eclipse).toBeTruthy();
    expect(vida).toBeTruthy();
    expect(cromo).toBeTruthy();
    expect(blades).toBeTruthy();
    expect(crossbar).toBeTruthy();
    expect(new Set([gallery, atlas, eclipse, vida, blades, cromo, crossbar]).size).toBe(7);
  });

  it("gives no cover to an unknown theme or one whose identity does not match", () => {
    expect(themeCoverFor(release("someone-else", "Hooandee Luminous Atlas"))).toBeUndefined();
    expect(themeCoverFor(release("hooandee-luminous-atlas", "Other Name"))).toBeUndefined();
  });
});

describe("themeDescriptionFor", () => {
  const hooandee = [
    ["hooandee-cromo", "Hooandee Cromo"],
    ["hooandee-crossbar", "Hooandee Crossbar"],
    ["hooandee-blades", "Hooandee Blades"],
    ["hooandee-vida", "Hooandee Vida"],
    ["hooandee-duo", "Hooandee Duo"],
    ["hooandee-gallery", "Hooandee Gallery"],
    ["hooandee-luminous-atlas", "Hooandee Luminous Atlas"],
    ["hooandee-eclipse", "Hooandee Eclipse"],
  ] as const;

  it("describes every Hooandee theme in every language from one place", () => {
    for (const [catalogId, cssLoaderName] of hooandee) {
      const lines = SUPPORTED_LANGUAGES.map((lang) => themeDescriptionFor(release(catalogId, cssLoaderName), lang));
      for (const line of lines) expect(line).not.toMatch(/published|publicada|pubblicata/i);
      expect(new Set(lines).size).toBe(SUPPORTED_LANGUAGES.length);
    }
  });

  it("keeps the published text for themes that are not Hooandee's or whose identity does not match", () => {
    expect(themeDescriptionFor(release("someone-else", "Someone"), "es")).toBe("Descripción publicada.");
    expect(themeDescriptionFor(release("someone-else", "Someone"), "de")).toBe("Published description.");
    expect(themeDescriptionFor(release("hooandee-eclipse", "Other Name"), "it")).toBe("Descrizione pubblicata.");
  });
});

describe("themeTaglineFor", () => {
  const hooandee = [
    ["hooandee-cromo", "Hooandee Cromo"],
    ["hooandee-crossbar", "Hooandee Crossbar"],
    ["hooandee-duo", "Hooandee Duo"],
    ["hooandee-gallery", "Hooandee Gallery"],
    ["hooandee-luminous-atlas", "Hooandee Luminous Atlas"],
    ["hooandee-eclipse", "Hooandee Eclipse"],
    ["hooandee-vida", "Hooandee Vida"],
    ["hooandee-blades", "Hooandee Blades"],
  ] as const;

  it("keeps localized taglines within the card’s line budget", () => {
    for (const [catalogId, cssLoaderName] of hooandee) {
      for (const lang of SUPPORTED_LANGUAGES) {
        const theme = release(catalogId, cssLoaderName);
        const line = themeTaglineFor(theme, lang);
        expect(line).not.toMatch(/published|publicada|pubblicata/i);
        expect(line.length).toBeLessThanOrEqual(themeTaglineWraps(theme) ? 96 : 48);
      }
    }
  });

  it("falls back to the published description for other themes", () => {
    expect(themeTaglineFor(release("someone-else", "Someone"), "es")).toBe("Descripción publicada.");
    expect(themeTaglineFor(release("hooandee-duo", "Other Name"), "en")).toBe("Published description.");
  });
});
