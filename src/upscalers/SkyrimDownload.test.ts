import { afterEach, expect, it, vi } from "vitest";
import guide from "../../game-recipes/guides/489830.json";

const list = vi.hoisted(() => vi.fn());
const navigate = vi.hoisted(() => vi.fn());
vi.mock("../api", () => ({ getUpscalerUserFileCandidates: list }));
vi.mock("../system/uiEvents", () => ({ recordUiEvent: vi.fn() }));
vi.mock("@decky/ui", () => ({ Navigation: { NavigateToExternalWeb: navigate } }));

import { cancelUserFileWatch, downloadUserFile, openSkyrimDownload, watchingFor } from "./userFileWatch";

afterEach(cancelUserFileWatch);

it("prevents a pending archive lookup from claiming a manual Skyrim download", async () => {
  let finish!: (value: { candidates: [] }) => void;
  list.mockReturnValueOnce(new Promise(resolve => { finish = resolve; }));
  const file = { id: "puredark-upscaler-base", page_url: "https://www.nexusmods.com/site/mods/502" };
  const lookup = downloadUserFile("2050650", file);
  openSkyrimDownload(guide.upscaling);
  finish({ candidates: [] });
  await lookup;
  expect(navigate.mock.calls).toEqual([[guide.upscaling]]);
  expect(watchingFor("2050650", file.id)).toBe(false);
});
