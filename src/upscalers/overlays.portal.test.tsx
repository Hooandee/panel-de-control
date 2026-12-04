// @vitest-environment happy-dom
import { act, cleanup, render } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

const hoisted = vi.hoisted(() => ({ currentDocument: null as Document | null }));
vi.mock("@decky/ui", () => ({ findSP: () => ({ document: hoisted.currentDocument ?? document }) }));
vi.mock("@decky/api", () => ({ routerHook: {}, callable: () => vi.fn().mockResolvedValue(null) }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
vi.mock("../platform/overGameComposition", () => ({ OverGameComposition: () => null }));
vi.mock("../platform/qamSurface", () => ({ subscribeQamSurface: () => () => {} }));
vi.mock("../tdp/useRunningGame", () => ({ useRunningGame: () => ({ liveAppid: 637650 }) }));
vi.mock("./gameInFront", () => ({ useGameInFront: () => true }));
vi.mock("./useOverlayLive", () => ({ useOverlayLive: () => ({ live: null, lossless: null, makoName: "Mako 5",
  makoSpatial: null, makoResolutionWarning: true, makoMultiplier: null }) }));

import { InGameBadge, publishOverview, writeInGameMode } from "./overlays";

afterEach(() => { cleanup(); vi.useRealTimers(); hoisted.currentDocument = null; });

it("keeps the in-game pill in the new Big Picture document without remounting the plugin", async () => {
  vi.useFakeTimers();
  publishOverview({ builds: [], installs: {} } as never);
  writeInGameMode("always");
  const replacement = document.implementation.createHTMLDocument("Big Picture");
  const view = render(<InGameBadge />);
  expect(document.getElementById("pdc-up-ingame")?.textContent).toContain("up.overlay.makoResolution");

  hoisted.currentDocument = replacement;
  await act(async () => { await vi.advanceTimersByTimeAsync(1499); });
  expect(replacement.getElementById("pdc-up-ingame")).toBeNull();
  await act(async () => { await vi.advanceTimersByTimeAsync(1); });
  expect(view.container.isConnected).toBe(true);
  expect(document.getElementById("pdc-up-ingame")).toBeNull();
  expect(replacement.getElementById("pdc-up-ingame")?.textContent).toContain("up.overlay.makoResolution");
});
