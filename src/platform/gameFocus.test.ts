// @vitest-environment happy-dom
import { afterEach, describe, expect, it, vi } from "vitest";

import { createSteamFocusPort, subscribeAppFocus } from "./gameFocus";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("recovers focus by polling when subscription fails", () => {
  vi.useFakeTimers();
  const focus = { Value: 769, Subscribe: () => { throw new Error("window closed"); } };
  vi.stubGlobal("SteamUIStore", { WindowStore: { GamepadUIMainWindowInstance: {
    m_CompositionStateStore: { GetCurrentlyFocusedAppidSubscribableValue: () => focus },
  } } });
  const changed = vi.fn();
  const stop = subscribeAppFocus(changed);
  focus.Value = 7;
  vi.advanceTimersByTime(1000);
  expect(changed).toHaveBeenLastCalledWith(7);
  stop();
  expect(vi.getTimerCount()).toBe(0);
});

function setup(route: { game: boolean }) {
  let emit: ((event: unknown) => void) | null = null;
  let unregistered = false;
  const port = createSteamFocusPort(() => ({
    RegisterForFocusChangeEvents: (cb) => { emit = cb; return { unregister: () => { unregistered = true; } }; },
  }), () => route.game);
  const seen: boolean[] = [];
  const stop = port.subscribe((front) => seen.push(front));
  return { emit: (event: unknown) => emit!(event), seen, stop, unregistered: () => unregistered };
}

const GAME = { focusedApp: { appid: 2493334645 } };
const STEAM = { focusedApp: { appid: 769 } };

describe("Steam focus port", () => {
  it("yields the game HUD throughout an active confirmation without leaving /apprunning", () => {
    vi.useFakeTimers();
    const doc = document;
    doc.body.innerHTML = `<div class="FullModalOverlay"><div class="ModalOverlayContent">
      <div class="GenericDialogBase"><button>Confirmar</button></div></div></div>`;
    vi.stubGlobal("SteamUIStore", { WindowStore: { GamepadUIMainWindowInstance: {
      m_locationPathname: "/apprunning", BrowserWindow: { document: doc },
    } } });
    const seen: boolean[] = [];
    const stop = createSteamFocusPort(() => ({
      RegisterForFocusChangeEvents(callback) { callback(STEAM); return {}; },
    })).subscribe(front => seen.push(front));
    const button = doc.querySelector("button")!;
    const modal = doc.querySelector(".ModalOverlayContent")!;
    modal.classList.add("active");
    button.focus();
    vi.advanceTimersByTime(250);
    button.blur();
    vi.advanceTimersByTime(250);
    expect(seen).toEqual([false, true]);
    modal.classList.remove("active");
    vi.advanceTimersByTime(250);
    stop();
    doc.body.replaceChildren();
    expect(seen).toEqual([false, true, false]);
  });

  it("reports Steam in front only when Steam's window holds focus away from the game", () => {
    vi.useFakeTimers();
    const focus = setup({ game: false });
    focus.emit(STEAM);
    focus.emit(GAME);
    focus.emit(GAME);
    focus.emit({ nonsense: true });
    expect(focus.seen).toEqual([true, false]);
    focus.stop();
    expect(focus.unregistered()).toBe(true);
  });

  it("keeps the game in front while a menu is open over it, and not once the user goes on to the library", () => {
    vi.useFakeTimers();
    const route = { game: true };
    const focus = setup(route);
    focus.emit(GAME);
    focus.emit(STEAM);
    vi.advanceTimersByTime(2000);
    expect(focus.seen).toEqual([false]);
    route.game = false;
    vi.advanceTimersByTime(250);
    expect(focus.seen).toEqual([false, true]);
  });

  it("closing the menu over the game never flickers Steam to the front", () => {
    vi.useFakeTimers();
    const focus = setup({ game: true });
    focus.emit(GAME);
    focus.emit(STEAM);
    vi.advanceTimersByTime(450);
    focus.emit(GAME);
    vi.advanceTimersByTime(1000);
    expect(focus.seen).toEqual([false]);
  });

  it("stops reading the route once it unsubscribes", () => {
    vi.useFakeTimers();
    const read = vi.fn(() => true);
    let emit: ((event: unknown) => void) | null = null;
    const stop = createSteamFocusPort(() => ({ RegisterForFocusChangeEvents: (cb) => { emit = cb; return {}; } }), read).subscribe(() => undefined);
    emit!(STEAM);
    stop();
    const calls = read.mock.calls.length;
    vi.advanceTimersByTime(1000);
    expect(read.mock.calls.length).toBe(calls);
  });

  it("is a no-op where Steam has no focus events", () => {
    const port = createSteamFocusPort(() => undefined);
    expect(() => port.subscribe(() => undefined)()).not.toThrow();
  });
});
