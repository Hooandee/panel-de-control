// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { readLosslessBranch, switchLosslessBranch, watchLosslessBranch } from "./losslessBranch";
import { recordUiEvent } from "../system/uiEvents";

vi.mock("../system/uiEvents", () => ({ recordUiEvent: vi.fn() }));

type Details = { strSelectedBeta?: string; vecBetas?: { strName: string }[]; eAppUpdateError?: number };
let emit: (details: Details) => void;
const unregister = vi.fn();
const join = vi.fn();
const available = { strSelectedBeta: "public", vecBetas: [{ strName: "lsfg-vk" }] };
const register = vi.fn((_appid: number, cb: typeof emit) => { emit = cb; return { unregister }; });
const host = window as unknown as { SteamClient?: unknown };

beforeEach(() => {
  vi.useFakeTimers();
  vi.mocked(recordUiEvent).mockClear();
  unregister.mockReset();
  join.mockReset();
  register.mockClear();
  host.SteamClient = { Apps: { RegisterForAppDetails: register, JoinAppContentBeta: join } };
});
afterEach(() => { delete host.SteamClient; vi.useRealTimers(); });

it("reports missing APIs explicitly without attempting a change", async () => {
  delete host.SteamClient;
  await expect(readLosslessBranch()).resolves.toEqual({ selected: null, available: false, supported: false });
  await expect(switchLosslessBranch()).rejects.toThrow("lsfg_branch_unsupported");
  expect(join).not.toHaveBeenCalled();
});

it("reads the actual selected branch and cleans up a synchronous callback", async () => {
  register.mockImplementationOnce((_id, cb) => { cb(available); return { unregister }; });
  await expect(readLosslessBranch()).resolves.toEqual({ selected: "public", available: true, supported: true });
  expect(unregister).toHaveBeenCalledTimes(1);
  expect(vi.getTimerCount()).toBe(0);
  expect(join).not.toHaveBeenCalled();
});

it("waits for branch readback and requests the exact application only once", async () => {
  const promise = switchLosslessBranch();
  const finished = vi.fn();
  void promise.then(finished);
  emit(available);
  emit(available);
  await Promise.resolve();
  expect(join).toHaveBeenCalledExactlyOnceWith(993090, "lsfg-vk");
  expect(finished).not.toHaveBeenCalled();
  emit({ ...available, strSelectedBeta: "lsfg-vk" });
  await expect(promise).resolves.toMatchObject({ selected: "lsfg-vk" });
  expect(unregister).toHaveBeenCalledTimes(1);
  expect(vi.getTimerCount()).toBe(0);
});

it("does not write when the desired branch is already selected", async () => {
  const promise = switchLosslessBranch();
  emit({ ...available, strSelectedBeta: "lsfg-vk" });
  await promise;
  expect(join).not.toHaveBeenCalled();
});

it("refuses an unavailable branch", async () => {
  const promise = switchLosslessBranch();
  const assertion = expect(promise).rejects.toThrow("lsfg_branch_unavailable");
  emit({ strSelectedBeta: "public", vecBetas: [] });
  await assertion;
  expect(join).not.toHaveBeenCalled();
  expect(unregister).toHaveBeenCalledTimes(1);
});

it("times out instead of claiming success from a successful request", async () => {
  const promise = switchLosslessBranch(100);
  const assertion = expect(promise).rejects.toThrow("lsfg_branch_timeout");
  emit(available);
  await vi.advanceTimersByTimeAsync(100);
  await assertion;
  expect(unregister).toHaveBeenCalledTimes(1);
  emit({ ...available, strSelectedBeta: "lsfg-vk" });
  expect(join).toHaveBeenCalledTimes(1);
});

it("keeps a missing read unknown", async () => {
  const promise = readLosslessBranch(100);
  emit({ vecBetas: [] });
  await vi.advanceTimersByTimeAsync(100);
  await expect(promise).resolves.toEqual({ selected: null, available: false, supported: true });
  expect(unregister).toHaveBeenCalledTimes(1);
});

it.each(["throw", "reject", "update"])("handles a %s failure and releases the subscription", async (failure) => {
  if (failure === "throw") join.mockImplementationOnce(() => { throw new Error("failure"); });
  if (failure === "reject") join.mockRejectedValueOnce(new Error("failure"));
  const promise = switchLosslessBranch();
  const assertion = expect(promise).rejects.toThrow(failure === "update" ? "lsfg_branch_update_failed" : "lsfg_branch_failed");
  emit(available);
  if (failure === "update") emit({ ...available, eAppUpdateError: 7 });
  await assertion;
  expect(unregister).toHaveBeenCalledTimes(1);
  expect(vi.getTimerCount()).toBe(0);
});

it("cancels pending work when its consumer unmounts", async () => {
  const controller = new AbortController();
  const promise = switchLosslessBranch(100, controller.signal);
  const assertion = expect(promise).rejects.toThrow("lsfg_branch_cancelled");
  controller.abort();
  await assertion;
  emit(available);
  expect(join).not.toHaveBeenCalled();
  expect(unregister).toHaveBeenCalledTimes(1);
  expect(vi.getTimerCount()).toBe(0);
});

it("traces requested and confirmed selection without claiming a download", async () => {
  const promise = switchLosslessBranch();
  emit(available);
  expect(recordUiEvent).toHaveBeenCalledExactlyOnceWith("upscalers", "lsfg_branch_requested", { appid: 993090, branch: "lsfg-vk" });
  emit({ ...available, strSelectedBeta: "lsfg-vk" });
  await promise;
  expect(recordUiEvent).toHaveBeenLastCalledWith("upscalers", "lsfg_branch_confirmed", { appid: 993090, branch: "lsfg-vk", requested: true, queued: false });
});

it("records a bounded failure code without exception details", async () => {
  join.mockImplementationOnce(() => { throw new Error("private detail"); });
  const promise = switchLosslessBranch();
  const assertion = expect(promise).rejects.toThrow("lsfg_branch_failed");
  emit(available);
  await assertion;
  expect(recordUiEvent).toHaveBeenLastCalledWith("upscalers", "lsfg_branch_failed", { appid: 993090, branch: "lsfg-vk", error: "lsfg_branch_failed" }, false);
});

it("opts out of the beta the way Steam's Betas page does for Lossless Scaling 4", async () => {
  const promise = switchLosslessBranch(15000, undefined, "public");
  emit({ strSelectedBeta: "lsfg-vk", vecBetas: [{ strName: "public" }, { strName: "lsfg-vk" }] });
  expect(join).toHaveBeenCalledExactlyOnceWith(993090, "");
  emit({ strSelectedBeta: "public", vecBetas: [{ strName: "public" }, { strName: "lsfg-vk" }] });
  await expect(promise).resolves.toMatchObject({ selected: "public" });
  expect(recordUiEvent).toHaveBeenCalledWith("upscalers", "lsfg_branch_requested", { appid: 993090, branch: "public" });
});

it("queues Steam's download after changing branch, which Steam does not always do by itself", async () => {
  const queue = vi.fn();
  (host.SteamClient as { Downloads?: unknown }).Downloads = { QueueAppUpdate: queue };
  const promise = switchLosslessBranch();
  emit(available);
  emit({ ...available, strSelectedBeta: "lsfg-vk" });
  await promise;
  expect(queue).toHaveBeenCalledExactlyOnceWith(993090, "0");
  expect(recordUiEvent).toHaveBeenCalledWith("upscalers", "lsfg_branch_confirmed", { appid: 993090, branch: "lsfg-vk", requested: true, queued: true });
});

it("does not queue anything when the branch was already selected", async () => {
  const queue = vi.fn();
  (host.SteamClient as { Downloads?: unknown }).Downloads = { QueueAppUpdate: queue };
  const promise = switchLosslessBranch();
  emit({ ...available, strSelectedBeta: "lsfg-vk" });
  await promise;
  expect(queue).not.toHaveBeenCalled();
});

it("treats the default branch as already selected whichever way Steam names it", async () => {
  for (const selected of ["public", ""]) {
    const promise = switchLosslessBranch(15000, undefined, "public");
    emit({ strSelectedBeta: selected, vecBetas: [] });
    await promise;
  }
  expect(join).not.toHaveBeenCalled();
});

it("watches Steam's branch: tells each change after the first reading, not repeats", () => {
  let push: (details: { strSelectedBeta?: string }) => void = () => {};
  const unregister = vi.fn();
  (window as unknown as { SteamClient: unknown }).SteamClient = { Apps: { RegisterForAppDetails: (_appid: number, callback: typeof push) => { push = callback; return { unregister }; } } };
  const changed = vi.fn();
  const stop = watchLosslessBranch(changed);
  push({ strSelectedBeta: "" });
  push({ strSelectedBeta: "" });
  expect(changed).not.toHaveBeenCalled();
  push({ strSelectedBeta: "lsfg-vk" });
  expect(changed).toHaveBeenCalledOnce();
  stop();
  expect(unregister).toHaveBeenCalledOnce();
});
