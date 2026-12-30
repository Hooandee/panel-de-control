// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ getUpscalerUserFileCandidates: vi.fn(), addUpscalerUserFile: vi.fn(),
  getUpscalerModCandidates: vi.fn(), setEclipseMod: vi.fn() }));
const ui = vi.hoisted(() => ({ Navigation: { NavigateToExternalWeb: vi.fn() } }));
const journal = vi.hoisted(() => ({ recordUiEvent: vi.fn() }));
vi.mock("../system/uiEvents", () => journal);
vi.mock("../api", () => api);
vi.mock("@decky/ui", () => ui);
import {
  cancelUserFileWatch, canRetryEclipse, downloadEclipse, downloadUserFile, forgetWatchFailure, onUserFileWatch,
  takePendingReinstall, watchFailure, watchingFor,
} from "./userFileWatch";

const file = { id: "puredark-upscaler-base", page_url: "https://www.nexusmods.com/site/mods/502",
  download_url: "https://www.nexusmods.com/site/mods/502?tab=files&file_id=2293" };
const old = { path: "/home/deck/Downloads/old.zip", filename: "old.zip", version: "1.1.2" };
const fresh = { path: "/home/deck/Downloads/UpscalerBasePlugin-502-1-1-2-9.zip", filename: "new.zip", version: "1.1.2" };

beforeEach(() => vi.useFakeTimers());
afterEach(() => { cancelUserFileWatch(); vi.useRealTimers(); vi.clearAllMocks(); takePendingReinstall("2050650"); });

it("opens the exact file page and adopts only the archive that arrives afterwards", async () => {
  api.getUpscalerUserFileCandidates.mockResolvedValue({ folder: "/d", candidates: [old] });
  api.addUpscalerUserFile.mockResolvedValue({ appid: "2050650", install: {} });
  const events: string[] = [];
  onUserFileWatch((event) => events.push(event.type));
  await downloadUserFile("2050650", file);
  expect(ui.Navigation.NavigateToExternalWeb).toHaveBeenCalledWith(file.download_url);
  expect(watchingFor("2050650", file.id)).toBe(true);
  await vi.advanceTimersByTimeAsync(3000);
  expect(api.addUpscalerUserFile).not.toHaveBeenCalled();
  api.getUpscalerUserFileCandidates.mockResolvedValue({ folder: "/d", candidates: [fresh, old] });
  await vi.advanceTimersByTimeAsync(3000);
  expect(api.addUpscalerUserFile).toHaveBeenCalledWith("2050650", file.id, fresh.path);
  expect(events).toEqual(["watching", "adopted"]);
  expect(watchingFor("2050650", file.id)).toBe(false);
  expect(takePendingReinstall("2050650")).toBe(true);
  expect(takePendingReinstall("2050650")).toBe(false);
});

it("does not open the browser if the wait was cancelled during the first scan", async () => {
  api.getUpscalerUserFileCandidates.mockResolvedValueOnce({ folder: "/d", candidates: [] });
  const opening = downloadUserFile("2050650", file);
  cancelUserFileWatch();
  await opening;
  expect(ui.Navigation.NavigateToExternalWeb).not.toHaveBeenCalled();
  expect(watchingFor("2050650", file.id)).toBe(false);
});

it("refreshes without activating when the import completes after cancellation", async () => {
  api.getUpscalerUserFileCandidates.mockResolvedValueOnce({ candidates: [] }).mockResolvedValue({ candidates: [fresh] });
  api.addUpscalerUserFile.mockImplementationOnce(async () => {
    cancelUserFileWatch();
    return { appid: "2050650", install: {} };
  });
  const ready = vi.fn();
  const events: string[] = [];
  const unsubscribe = onUserFileWatch(event => events.push(event.type));
  await downloadUserFile("2050650", file, ready);
  await vi.advanceTimersByTimeAsync(3000);
  unsubscribe();
  expect(events).toEqual(["watching", "stopped", "refresh"]);
  expect(ready).not.toHaveBeenCalled();
  expect(takePendingReinstall("2050650")).toBe(false);
});

it("does not adopt an old archive when the initial scan fails", async () => {
  api.getUpscalerUserFileCandidates.mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValue({ folder: "/d", candidates: [old] });
  await downloadUserFile("2050650", file);
  await vi.advanceTimersByTimeAsync(6000);
  expect(api.addUpscalerUserFile).not.toHaveBeenCalled();
  expect(watchingFor("2050650", file.id)).toBe(false);
});

it("gives up after a while and can be cancelled", async () => {
  api.getUpscalerUserFileCandidates.mockResolvedValue({ folder: "/d", candidates: [] });
  const events: string[] = [];
  onUserFileWatch((event) => events.push(event.type));
  await downloadUserFile("2050650", file);
  await vi.advanceTimersByTimeAsync(16 * 60 * 1000);
  // PDC-JXY8 (#1443): the wait ran out silently.
  expect(events).toEqual(["watching", "failed"]);
  expect(watchingFor("2050650", file.id)).toBe(false);
  expect(journal.recordUiEvent.mock.calls.map(([, , fields, ok]) => [fields.event, fields.code, ok])).toEqual([
    ["watching", undefined, true], ["failed", "watch_expired", false]]);
});

it("leaves nothing to reinstall when the game had no install yet", async () => {
  api.getUpscalerUserFileCandidates.mockResolvedValueOnce({ folder: "/d", candidates: [] })
    .mockResolvedValue({ folder: "/d", candidates: [fresh] });
  api.addUpscalerUserFile.mockResolvedValue({ appid: "2050650", install: null });
  await downloadUserFile("2050650", file);
  await vi.advanceTimersByTimeAsync(3000);
  expect(api.addUpscalerUserFile).toHaveBeenCalled();
  expect(takePendingReinstall("2050650")).toBe(false);
});

it("keeps a single watch when pressed twice and releases the first card", async () => {
  api.getUpscalerUserFileCandidates.mockResolvedValue({ folder: "/d", candidates: [] });
  const events: string[] = [];
  onUserFileWatch((event) => events.push(`${event.type}:${event.dependency}`));
  await downloadUserFile("2050650", file);
  await Promise.all([downloadUserFile("2050650", { ...file, id: "other" }), downloadUserFile("2050650", file)]);
  expect(events).toEqual([`watching:${file.id}`, `stopped:${file.id}`, `watching:${file.id}`]);
  api.getUpscalerUserFileCandidates.mockClear();
  await vi.advanceTimersByTimeAsync(3000);
  expect(api.getUpscalerUserFileCandidates).toHaveBeenCalledTimes(1);
  cancelUserFileWatch();
  await vi.advanceTimersByTimeAsync(9000);
  expect(api.getUpscalerUserFileCandidates).toHaveBeenCalledTimes(1);
});

it("keeps watching while an install is running and adopts once it ends", async () => {
  api.getUpscalerUserFileCandidates.mockResolvedValue({ folder: "/d", candidates: [] });
  await downloadUserFile("2050650", file);
  api.getUpscalerUserFileCandidates.mockResolvedValue({ folder: "/d", candidates: [fresh] });
  api.addUpscalerUserFile.mockRejectedValueOnce(new Error("busy")).mockResolvedValue({ appid: "2050650", install: {} });
  const events: string[] = [];
  onUserFileWatch((event) => events.push(event.type));
  await vi.advanceTimersByTimeAsync(3000);
  expect(watchingFor("2050650", file.id)).toBe(true);
  await vi.advanceTimersByTimeAsync(3000);
  expect(events).toEqual(["adopted"]);
  expect(watchingFor("2050650", file.id)).toBe(false);
});

it("keeps the download that waited for the game retryable while another one is watched for", async () => {
  const url = "https://example.org/Dawnwalker.rar";
  const archive = { path: "/d/Dawnwalker.rar", filename: "Dawnwalker.rar", size: 9, modified: "1", identity: "i" };
  api.getUpscalerModCandidates.mockResolvedValue({ folder: "/d", candidates: [] });
  api.setEclipseMod.mockRejectedValueOnce(new Error("game_running"));
  await downloadEclipse("3751260", url);
  api.getUpscalerModCandidates.mockResolvedValue({ folder: "/d", candidates: [archive] });
  await vi.advanceTimersByTimeAsync(9000);
  expect(watchFailure("3751260", "eclipse")).toBe("game_running");
  await downloadEclipse("3751260", url);
  expect(watchFailure("3751260", "eclipse")).toBeNull();
  await vi.advanceTimersByTimeAsync(15 * 60 * 1000 + 6000);
  expect(watchFailure("3751260", "eclipse")).toBe("watch_expired");
  expect(canRetryEclipse("3751260")).toBe(true);
  forgetWatchFailure("3751260", "eclipse");
});
