import { afterEach, expect, it, vi } from "vitest";

const list = vi.hoisted(() => vi.fn());
const adopt = vi.hoisted(() => vi.fn());
const navigate = vi.hoisted(() => vi.fn());
vi.mock("../api", () => ({ getUpscalerUserFileCandidates: list, addUpscalerUserFile: adopt }));
vi.mock("../system/uiEvents", () => ({ recordUiEvent: vi.fn() }));
vi.mock("@decky/ui", () => ({ Navigation: { NavigateToExternalWeb: navigate } }));

import { cancelUserFileWatch, downloadUserFile, onUserFileWatch, watchingFor } from "./userFileWatch";

afterEach(() => { cancelUserFileWatch(); vi.useRealTimers(); });

it("opens SKSE's download and adopts the new archive through the shared watcher", async () => {
  vi.useFakeTimers();
  const appid = "489830";
  const file = { id: "skyrim-skse", page_url: "https://skse.silverlock.org/" };
  const path = "/home/deck/Downloads/skse64_2_03_01.7z";
  const detail = { appid, install: null };
  list.mockResolvedValueOnce({ candidates: [] }).mockResolvedValueOnce({ candidates: [{ path }] });
  adopt.mockResolvedValueOnce(detail);
  const listener = vi.fn();
  const removeListener = onUserFileWatch(listener);
  try {
    await downloadUserFile(appid, file);
    expect(navigate).toHaveBeenCalledWith(file.page_url);
    expect(watchingFor(appid, file.id)).toBe(true);
    await vi.advanceTimersByTimeAsync(3000);
    expect(adopt).toHaveBeenCalledWith(appid, file.id, path);
    expect(listener).toHaveBeenLastCalledWith({ type: "adopted", appid, dependency: file.id, detail });
    expect(watchingFor(appid, file.id)).toBe(false);
  } finally {
    removeListener();
  }
});
