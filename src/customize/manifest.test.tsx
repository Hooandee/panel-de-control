import { describe, expect, it } from "vitest";

import {
  blockAvailableInMode,
  blockOrder,
  blocksForSection,
  CATEGORY_IDS,
  customizationBlocks,
  pickableBlocksForSection,
  PINNED_TAB,
  subitemsFor,
  TABS,
} from "./manifest";

describe("section block ownership", () => {
  it("keeps CPU and GPU in Power, with what else changes with the charger", () => {
    expect(blockOrder("power")).toEqual(expect.arrayContaining(["cpu", "gpu"]));
    expect(blockOrder("system")).not.toEqual(expect.arrayContaining(["cpu"]));
    expect(blockOrder("system")).not.toContain("gpu");
  });

  it("offers AYANEO Magic Modules as a controller block", () => {
    expect(blockOrder("mandos")).toContain("magicModules");
  });
});

describe("theme section registration", () => {
  it("gives every tab dashboard presentation metadata", () => {
    for (const tab of TABS) {
      expect(tab.descriptionKey).toBe(`nav.${tab.id}.desc`);
      expect(tab.accent).toMatch(/^#[0-9a-f]{6}$/i);
      expect(typeof tab.icon).toBe("function");
    }
  });

  it("keeps Themes customizable immediately before pinned Settings", () => {
    expect(TABS.slice(-2).map((tab) => tab.id)).toEqual(["themes", "settings"]);
    expect(CATEGORY_IDS).toContain("themes");
    expect(CATEGORY_IDS).not.toContain(PINNED_TAB);
  });
});

describe("desktop-only customization blocks", () => {
  it("offers native Steam performance controls in both device modes", () => {
    expect(blocksForSection("power", false).map((block) => block.id)).not.toContain("desktopPower");
    expect(blocksForSection("power", true).map((block) => block.id)).toEqual([
      "desktopPower",
      "cpu",
      "gpu",
      "steamPerformance",
    ]);
  });

  it("places Steam's controls after everything the power tabs frame", () => {
    expect(blocksForSection("power", false).map((block) => block.id)).toEqual([
      "autoTdp",
      "fpsLimit",
      "cpu",
      "gpu",
      "steamPerformance",
    ]);
  });

  it("allows the independent Steam block in custom views", () => {
    expect(pickableBlocksForSection("power", false, null).map((block) => block.id)).toEqual([
      "tdp",
      "tdpWatts",
      "autoTdp",
      "fpsLimit",
      "cpu",
      "gpu",
      "steamPerformance",
    ]);
  });

  it("offers the watts-only TDP block on handhelds but never in the section or on desktop", () => {
    expect(blocksForSection("power", false).map((block) => block.id)).not.toContain("tdpWatts");
    expect(blockAvailableInMode("tdpWatts", false)).toBe(true);
    expect(blockAvailableInMode("tdpWatts", true)).toBe(false);
  });

  it("keeps the desktop core visible with a stale handheld presence cache", () => {
    expect(customizationBlocks("power", true, ["autoTdp"]).map((block) => block.id))
      .toEqual(["desktopPower", "steamPerformance"]);
  });
});

describe("battery customization", () => {
  it("offers charge-limit ownership only when the backend supports it", () => {
    expect(subitemsFor("battery", false).map((item) => item.id)).toEqual(["health"]);
    expect(subitemsFor("battery", true).map((item) => item.id)).toEqual(["health", "limit"]);
    expect(subitemsFor("battery", true).find((item) => item.id === "limit")?.moduleId).toBe("chargeLimit");
  });
});
