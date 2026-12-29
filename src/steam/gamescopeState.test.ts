import { beforeEach, expect, it, vi } from "vitest";

const steam = vi.hoisted(() => ({ exports: [] as unknown[] }));
vi.mock("@decky/ui", () => ({ findModuleExport: (match: (value: unknown) => boolean) => steam.exports.find(match) }));

type Field = [number, unknown];
/** Fields in order, as the reader Steam hands over gives them. */
function reader(fields: Field[]) {
  let at = -1;
  const value = () => fields[at][1];
  return {
    nextField: () => ++at < fields.length, isEndGroup: () => false, getFieldNumber: () => fields[at][0],
    isDelimited: () => Array.isArray(value()), skipField: vi.fn(), readBool: value, readInt32: value, readPackedInt32: value,
    readMessage: (target: unknown, read: (target: unknown, inner: unknown) => void) => read(target, reader(value() as Field[])),
  };
}

const request = { body: "empty" };
const service = { GetAppsWithBackgroundVideo: (_: object, transport: any) => transport.SendMsg("GameRecording#1", request, null, { site: 1 }) };

beforeEach(() => { vi.resetModules(); steam.exports = []; });

it("asks Steam for the screen's frame rates without sending the borrowed request", async () => {
  const SendMsg = vi.fn(async (_name: string, _request: unknown, Response: any, _options: unknown) => {
    const body = Response.deserializeBinaryFromReader(new Response(), reader([[1, [[1, true], [4, true], [5, [[1, "screen"], [4, [60, 120]], [5, 30], [5, 60]]]]]]));
    return { BSuccess: () => true, Body: () => body };
  });
  steam.exports = [{ SendMsg, MakeReady: () => {} }, service];
  const { gamescopeState } = await import("./gamescopeState");
  expect(gamescopeState()).toBeNull();
  await vi.waitFor(() => expect(gamescopeState()).toEqual({
    is_app_refresh_rate_supported: true, is_refresh_rate_switching_restricted: false,
    active_display_info: { supported_refresh_rates: [60, 120], supported_frame_rates: [30, 60] },
  }));
  expect(SendMsg).toHaveBeenCalledTimes(1);
  expect(SendMsg.mock.calls[0].slice(0, 2)).toEqual(["Gamescope.GetState#1", request]);
});

it("forgets a screen it can no longer ask about, and one that is not there any more", async () => {
  vi.useFakeTimers();
  let answer: () => Promise<unknown> = async () => ({ BSuccess: () => true, Body: () => ({ state: { seen: true } }) });
  const SendMsg = vi.fn(() => answer());
  steam.exports = [{ SendMsg, MakeReady: () => {} }, service];
  const { gamescopeState } = await import("./gamescopeState");
  gamescopeState("one"); await vi.advanceTimersByTimeAsync(0);
  expect(gamescopeState("one")).toEqual({ seen: true });
  answer = () => new Promise(() => {});
  await vi.advanceTimersByTimeAsync(20_000);
  expect(gamescopeState("one")).toEqual({ seen: true });
  await vi.advanceTimersByTimeAsync(70_000);
  gamescopeState("one");
  await vi.advanceTimersByTimeAsync(70_000);
  expect(gamescopeState("one")).toBeNull();
  expect(SendMsg.mock.calls.length).toBeGreaterThan(2);
  answer = async () => ({ BSuccess: () => true, Body: () => ({ state: { seen: true } }) });
  gamescopeState("two"); await vi.advanceTimersByTimeAsync(0);
  expect(gamescopeState("two")).toEqual({ seen: true });
  expect(gamescopeState("one")).toBeNull();
  vi.useRealTimers();
});

it("stays unknown on a client without that channel", async () => {
  const { gamescopeState } = await import("./gamescopeState");
  gamescopeState();
  await Promise.resolve();
  expect(gamescopeState()).toBeNull();
});
