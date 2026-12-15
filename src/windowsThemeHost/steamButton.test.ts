import { afterEach, describe, expect, it, vi } from "vitest";

import { installSteamButtonHome, PRESS_HOME_WAIT_MS, RAISE_GAME_BINDING } from "./steamButton";

type Activated = (pid: number, appId: number, active: boolean, user: boolean) => void;

function steam() {
  const calls: string[] = [];
  let activated: Activated | undefined;
  let requested: (() => void) | undefined;
  let historyListener: ((location: { pathname?: string }) => void) | undefined;
  const state = { focusedAppid: 769 as number, pathname: "/library/home", bigPictureFocused: false };
  const focusListeners: (() => void)[] = [];
  const overlayPrototype = { OnHomeButtonPressed() { calls.push("steam overlay menu"); } };
  const overlay = Object.assign(Object.create(overlayPrototype), { MainRunningAppID: 2514320289 });
  const scope = {
    SteamClient: {
      Overlay: {
        RegisterForOverlayActivated: (callback: Activated) => { activated = callback; return { unregister: () => calls.push("unregistered") }; },
        RegisterForActivateOverlayRequests: (callback: () => void) => { requested = callback; return { unregister() {} }; },
        SetOverlayState: (gameId: string, mode: number) => calls.push(`overlay ${gameId} ${mode}`),
      },
      Apps: { RaiseWindowForGame: (gameId: string) => { calls.push(`raise ${gameId}`); return Promise.resolve(2); } },
    },
    SteamUIStore: {
      RunningApps: [{ appid: 2514320289, m_gameid: "10798923412957822976" }],
      WindowStore: {
        GamepadUIMainWindowInstance: {
          MainRunningAppID: 2514320289,
          m_CompositionStateStore: { GetCurrentlyFocusedAppidSubscribableValue: () => ({ Value: state.focusedAppid }) },
          GetFocusNavContext: () => ({ SetActive: (active: boolean) => calls.push(`context ${active}`) }),
          Navigator: { Home: () => calls.push("home") },
          BrowserWindow: {
            document: { hasFocus: () => state.bigPictureFocused, dispatchEvent: (event: Event) => { calls.push(`event ${event.type}`); return true; } },
            addEventListener: (_type: string, listener: () => void) => { focusListeners.push(listener); },
            removeEventListener: () => {},
            SteamClient: { Window: { BringToFront: () => calls.push("front") } },
          },
          m_history: { location: { get pathname() { return state.pathname; } }, listen: (listener: (location: { pathname?: string }) => void) => { historyListener = listener; return () => calls.push("unlisten"); } },
        },
        m_mapOverlayPopupByPID: new Map([[19984, overlay]]),
      },
    },
  };
  return {
    scope: scope as unknown as typeof globalThis,
    calls,
    overlay,
    activate: (active: boolean, user = true) => activated?.(19984, 2514320289, active, user),
    gameRequest: () => requested?.(),
    navigate: (pathname: string) => { state.pathname = pathname; historyListener?.({ pathname }); },
    state,
    focusBigPicture: () => { state.bigPictureFocused = true; focusListeners.forEach((listener) => listener()); },
  };
}

const errors: string[] = [];
const log = (code: string) => { errors.push(code); };

afterEach(() => {
  errors.length = 0;
  vi.useRealTimers();
});

describe("Steam button on Windows", () => {
  it("goes back to Big Picture's Home over the game, keeping the controller on Steam's UI", () => {
    vi.useFakeTimers();
    const { scope, calls, overlay } = steam();
    const stop = installSteamButtonHome(scope, () => true, log);

    overlay.OnHomeButtonPressed();
    vi.advanceTimersByTime(500);

    expect(calls).toEqual(["overlay 10798923412957822976 2", "home", "event pdc-hyb-home-press", "front", "context true", "context true", "context true"]);
    stop();
    calls.length = 0;
    overlay.OnHomeButtonPressed();
    expect(calls).toEqual(["steam overlay menu"]);
  });

  it("takes Big Picture back when the player opens the overlay another way, but not when the game asks for it", () => {
    const { scope, calls, activate, gameRequest } = steam();
    const stop = installSteamButtonHome(scope, () => true, log);

    activate(true);
    expect(calls.slice(0, 4)).toEqual(["overlay 10798923412957822976 2", "home", "event pdc-hyb-home-press", "front"]);

    calls.length = 0;
    activate(false, false);
    gameRequest();
    activate(true);
    expect(calls).toEqual([]);
    stop();
  });

  it("raises the game when Big Picture resumes it, and asks the companion to raise its window too", () => {
    const { scope, calls, navigate } = steam();
    Object.assign(scope, { [RAISE_GAME_BINDING]: (gameId: string) => calls.push(`companion raise ${gameId}`) });
    const stop = installSteamButtonHome(scope, () => true, log);

    navigate("/library/home");
    navigate("/apprunning");

    expect(calls).toEqual(["overlay 10798923412957822976 0", "raise 10798923412957822976", "companion raise 10798923412957822976"]);
    stop();
    expect(errors).toEqual([]);
  });

  it("lets a frozen game thaw before raising it: a frozen window does not come up and Steam goes back Home", () => {
    vi.useFakeTimers();
    const { scope, calls, navigate } = steam();
    let held = true;
    const thaw = () => { const wait = held ? 300 : 0; held = false; return wait; };
    const stop = installSteamButtonHome(scope, () => true, log, globalThis, thaw);

    navigate("/apprunning");
    expect(calls).toEqual([]);
    vi.advanceTimersByTime(299);
    expect(calls).toEqual([]);
    vi.advanceTimersByTime(1);
    expect(calls).toEqual(["overlay 10798923412957822976 0", "raise 10798923412957822976"]);

    // Nothing frozen: raised at once, as before.
    navigate("/library/home");
    navigate("/apprunning");
    expect(calls.slice(-1)).toEqual(["raise 10798923412957822976"]);
    stop();
    expect(errors).toEqual([]);
  });

  describe("the Xbox button Game Bar keeps from Steam (pressHome)", () => {
    function withPage(hidden: boolean) {
      const harness = steam();
      const main = (harness.scope as unknown as { SteamUIStore: { WindowStore: { GamepadUIMainWindowInstance: { OnHomeButtonPressed?: () => void; BrowserWindow: { document: object } } } } }).SteamUIStore.WindowStore.GamepadUIMainWindowInstance;
      main.OnHomeButtonPressed = () => { harness.calls.push("theme home"); };
      Object.defineProperty(main.BrowserWindow.document, "hidden", { get: () => hidden });
      return { ...harness, main };
    }

    it("lets the theme answer its Steam button while Big Picture is in front", () => {
      vi.useFakeTimers();
      const { scope, calls, state } = withPage(false);
      state.bigPictureFocused = true;
      const home = installSteamButtonHome(scope, () => true, log);
      expect(home.pressHome()).toBe("scheduled");
      expect(calls).toEqual([]);
      vi.advanceTimersByTime(PRESS_HOME_WAIT_MS);
      expect(calls).toEqual(["theme home"]);
      home();
    });

    it("brings Big Picture Home over a game in front, as the overlay's button does", () => {
      vi.useFakeTimers();
      const { scope, calls, state } = withPage(true);
      state.pathname = "/apprunning";
      const home = installSteamButtonHome(scope, () => true, log);
      home.pressHome();
      vi.advanceTimersByTime(PRESS_HOME_WAIT_MS);
      expect(calls.slice(0, 4)).toEqual(["overlay 10798923412957822976 2", "home", "event pdc-hyb-home-press", "front"]);
      expect(calls).not.toContain("theme home");
      home();
    });

    it("stands down when Steam answered the button itself, and without a mounted theme", () => {
      vi.useFakeTimers();
      const { scope, calls, state, navigate } = withPage(false);
      state.bigPictureFocused = true;
      const home = installSteamButtonHome(scope, () => true, log);
      home.pressHome();
      navigate("/library/app/570");
      vi.advanceTimersByTime(PRESS_HOME_WAIT_MS);
      expect(calls).toEqual([]);
      home();

      const idle = installSteamButtonHome(withPage(false).scope, () => false, log);
      expect(idle.pressHome()).toBe("inactive");
      idle();
    });

    it("leaves Game Bar usable when it opens over a running game", () => {
      vi.useFakeTimers();
      const { scope, calls } = withPage(true);
      const home = installSteamButtonHome(scope, () => true, log);
      expect(home.gameBarShown(false)).toBe("game");
      vi.advanceTimersByTime(PRESS_HOME_WAIT_MS * 2);
      expect(calls).toEqual([]);
      home();
    });

    it("does nothing when Game Bar opens over Big Picture with a game behind it", () => {
      vi.useFakeTimers();
      const { scope, calls, state } = withPage(false);
      state.bigPictureFocused = true;
      const home = installSteamButtonHome(scope, () => true, log);
      expect(home.gameBarShown(true)).toBe("none");
      vi.advanceTimersByTime(PRESS_HOME_WAIT_MS);
      expect(calls).toEqual([]);
      home();
    });

    it("counts a hybrid theme's launch screen over Big Picture as the game in front", () => {
      const { scope, state } = withPage(false);
      state.bigPictureFocused = true;
      const page = (scope as unknown as { SteamUIStore: { WindowStore: { GamepadUIMainWindowInstance: { BrowserWindow: { document: Record<string, unknown> } } } } }).SteamUIStore.WindowStore.GamepadUIMainWindowInstance.BrowserWindow.document;
      let screen: { hidden: boolean } | null = { hidden: false };
      page.querySelector = (selector: string) => (selector === "[data-pdc-hyb-launch]" ? screen : null);
      const home = installSteamButtonHome(scope, () => true, log);
      expect(home.gameBarShown(true)).toBe("game");
      screen = { hidden: true };
      expect(home.gameBarShown(true)).toBe("none");
      screen = null;
      expect(home.gameBarShown(true)).toBe("none");
      home();
    });

    it("waits for Big Picture to regain focus and ignores stale presses and a menu Steam already opened", () => {
      vi.useFakeTimers();
      const page = withPage(false);
      const button = installSteamButtonHome(page.scope, () => true, log);
      button.steamMenu(() => true);
      expect(page.calls).toEqual([]);
      page.focusBigPicture();
      expect(page.calls).toEqual(["theme home"]);
      page.state.bigPictureFocused = false;
      button.steamMenu(() => true);
      vi.advanceTimersByTime(1100);
      page.focusBigPicture();
      Object.assign(page.main, { MenuStore: { GetOpenSideMenu: () => 1 } });
      button.steamMenu(() => true);
      expect(page.calls).toEqual(["theme home"]);
      button();
    });

    it("does nothing when Game Bar opens and no game runs", () => {
      vi.useFakeTimers();
      const harness = withPage(false);
      const store = (harness.scope as unknown as { SteamUIStore: { RunningApps: unknown[]; WindowStore: { GamepadUIMainWindowInstance: { MainRunningAppID?: number } } } }).SteamUIStore;
      store.RunningApps = [];
      store.WindowStore.GamepadUIMainWindowInstance.MainRunningAppID = undefined;
      const home = installSteamButtonHome(harness.scope, () => true, log);
      expect(home.gameRunning()).toBe(false);
      expect(home.gameBarShown(false)).toBe("none");
      expect(home.gameBarShown(true)).toBe("none");
      vi.advanceTimersByTime(PRESS_HOME_WAIT_MS);
      expect(harness.calls).toEqual([]);
      home();
    });

    it("leaves the Home over the game to Steam where its overlay just answered the same button", () => {
      const { scope, calls, activate } = withPage(true);
      const home = installSteamButtonHome(scope, () => true, log);
      activate(false);
      calls.length = 0;
      expect(home.gameHome()).toBe("steam_had_button");
      expect(calls).toEqual([]);
      home();
    });

    it("lets a theme handle the double press in the game and still honors explicit Home", () => {
      vi.useFakeTimers();
      const { scope, calls, main, activate } = withPage(true);
      const doc = new EventTarget();
      Object.assign(main.BrowserWindow.document, { dispatchEvent: doc.dispatchEvent.bind(doc) });
      doc.addEventListener("pdc-game-menu", event => {
        calls.push("game menu");
        event.preventDefault();
      });
      const stop = installSteamButtonHome(scope, () => true, log);
      expect(stop.gameBarShown(false)).toBe("game");
      expect(calls).toEqual([]);
      expect(stop.gameHome()).toBe("game_menu");
      activate(true);
      vi.advanceTimersByTime(500);
      expect(calls).toEqual(["game menu"]);
      expect(stop.gameHome(true)).toBe("game_home");
      expect(calls.filter(action => action === "home")).toHaveLength(1);
      stop();
    });

    it("brings Big Picture Home over the game at once for gameHome", () => {
      const { scope, calls } = withPage(true);
      const home = installSteamButtonHome(scope, () => true, log);
      expect(home.gameRunning()).toBe(true);
      expect(home.gameHome()).toBe("game_home");
      expect(calls.slice(0, 5)).toEqual(["event pdc-game-menu", "overlay 10798923412957822976 2", "home", "event pdc-hyb-home-press", "front"]);
      home();

      const idle = installSteamButtonHome(withPage(true).scope, () => false, log);
      expect(idle.gameBarShown(false)).toBe("inactive");
      expect(idle.gameHome()).toBe("inactive");
      idle();
    });
  });

  it("leaves Steam alone while no theme runtime is mounted", () => {
    const { scope, calls, overlay, activate, navigate } = steam();
    const stop = installSteamButtonHome(scope, () => false, log);

    overlay.OnHomeButtonPressed();
    activate(true);
    navigate("/apprunning");

    expect(calls).toEqual(["steam overlay menu"]);
    stop();
  });

  it("keeps the controller on Big Picture however it comes back over a running game", () => {
    vi.useFakeTimers();
    const { scope, calls, state, focusBigPicture, navigate } = steam();
    const stop = installSteamButtonHome(scope, () => true, log);

    state.focusedAppid = 2514320289;
    focusBigPicture();
    vi.advanceTimersByTime(500);
    expect(calls).toEqual(["overlay 10798923412957822976 2", "context true", "context true", "context true"]);

    calls.length = 0;
    state.focusedAppid = 769;
    vi.advanceTimersByTime(1_000);
    expect(calls).toEqual([]);

    state.focusedAppid = 2514320289;
    navigate("/apprunning");
    vi.advanceTimersByTime(1_000);
    expect(calls).toEqual(["overlay 10798923412957822976 0", "raise 10798923412957822976"]);
    stop();
  });

  it("goes Home when the player comes back to Big Picture over the running game's page", () => {
    vi.useFakeTimers();
    const { scope, calls, state, focusBigPicture, navigate } = steam();
    const stop = installSteamButtonHome(scope, () => true, log);
    navigate("/apprunning");
    calls.length = 0;

    state.focusedAppid = 2514320289;
    focusBigPicture();

    expect(calls.slice(0, 4)).toEqual(["overlay 10798923412957822976 2", "home", "event pdc-hyb-home-press", "front"]);
    stop();
  });
});
