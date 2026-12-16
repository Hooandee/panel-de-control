import { describe, expect, it } from "vitest";

import { createDefaultLayout } from "../customize/layout";
import { buildPanelQamCatalog } from "./panelCatalog";

const options = {
  device: { key: "steam_deck_oled", selective_paddles: true },
  desktopMode: false,
  disabled: new Set<string>(),
  layout: createDefaultLayout(),
  present: () => null,
};

describe("Panel QAM catalog", () => {
  it("offers rear buttons but not Steam Machine accessories on Deck", () => {
    const tokens = buildPanelQamCatalog([], options).map((entry) => entry.token);

    expect(tokens).toContain("pdc:section:mandos");
    const unavailable = buildPanelQamCatalog([], { ...options, device: { key: "steam_deck_oled" } });
    expect(unavailable.map((entry) => entry.token)).not.toContain("pdc:section:mandos");
    expect(tokens).not.toContain("pdc:section:accessories");
    expect(tokens).toContain("pdc:section:hud");
    expect(tokens).toContain("pdc:section:cleaner");
  });

  it("does not offer a disabled section or one with no visible content", () => {
    const disabledTokens = buildPanelQamCatalog([], {
      ...options,
      disabled: new Set(["fans"]),
    }).map((entry) => entry.token);
    const emptyTokens = buildPanelQamCatalog([], {
      ...options,
      layout: {
        ...options.layout,
        blocks: {
          system: {
            order: [],
            hidden: ["eco", "battery", "cpu", "gpu", "brightness", "volume", "colores", "consoleLight", "consoleTemps", "consoleThermal"],
          },
        },
      },
    }).map((entry) => entry.token);

    expect(disabledTokens).not.toContain("pdc:section:fans");
    expect(emptyTokens).not.toContain("pdc:section:system");
  });

});
