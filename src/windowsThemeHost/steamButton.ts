// On Windows a running game gets Steam's in-game overlay: the Steam button opens that overlay's own menu instead of
// Big Picture, which is where the theme lives. While a theme runtime is mounted the button goes back to Big Picture's
// Home over the game, as on a console, and resuming the game raises its window again. When Big Picture comes back
// over a running game (Game Bar, Alt+Tab), Steam keeps the controller on the game until the game's overlay state says
// Steam's UI is in front: that state is set whenever Big Picture has focus outside the running game's page.

/** Steam's composition modes (`SetOverlayState`): with the game's overlay state above Hidden, Steam gives the
 * controller to its own UI (focused appid 769); Hidden gives it back to the game. */
const COMPOSITION_HIDDEN = 0;
const COMPOSITION_OVERLAY = 2;
/** Hybrid themes' STEAM press (hooandee-private-themes `runtime/hybridSteamButton.ts`). */
const HYBRID_HOME_PRESS = "pdc-hyb-home-press";
const HYBRID_LAUNCH_SCREEN = "[data-pdc-hyb-launch]";
/** The overlay takes the navigation context when it activates; Big Picture's is taken back after it. */
const REACTIVATE_DELAYS_MS = [0, 120, 400];
/** A game asking for its overlay (store page, purchase) is followed within this window by the activation. */
const GAME_REQUEST_WINDOW_MS = 1_500;
/** Where Steam also gets the Xbox button, its overlay opens with Game Bar: Steam answers, the companion stands down. */
const STEAM_HAD_BUTTON_MS = 1_500;
const OVERLAY_POLL_MS = 1_000;
/** The companion's DevTools binding that raises the game's window as well. */
export const RAISE_GAME_BINDING = "pdcHostRaiseGame";
/** Steam's own UI in its focus events and composition queue. */
const STEAM_UI_APPID = 769;

interface Unregistrable {
  unregister?(): void;
}

interface SteamHistory {
  location?: { pathname?: string };
  listen?(listener: (location: { pathname?: string }) => void): () => void;
}

interface NavigationContext {
  SetActive?(active: boolean, window?: unknown): void;
}

interface SteamWindowInstance {
  OnHomeButtonPressed?(...args: unknown[]): unknown;
  MenuStore?: { GetOpenSideMenu?(): number };
  m_CompositionStateStore?: { GetCurrentlyFocusedAppidSubscribableValue?(): { Value?: unknown } };
  GetFocusNavContext?(): NavigationContext | undefined;
  MainRunningAppID?: number;
  Navigator?: { Home?(): void };
  BrowserWindow?: (Pick<Window, "addEventListener" | "removeEventListener"> & {
    document?: Pick<Document, "hasFocus"> & Partial<Pick<Document, "dispatchEvent" | "querySelector">> & { hidden?: boolean };
    SteamClient?: { Window?: { BringToFront?(): void } };
  }) | null;
  m_history?: SteamHistory;
}

interface SteamButtonScope {
  SteamClient?: {
    Overlay?: {
      RegisterForOverlayActivated?(callback: (pid: number, appId: number, active: boolean, user: boolean) => void): Unregistrable | undefined;
      RegisterForActivateOverlayRequests?(callback: (...args: unknown[]) => void): Unregistrable | undefined;
      SetOverlayState?(gameId: string, mode: number): void;
    };
    Apps?: { RaiseWindowForGame?(gameId: string): unknown };
  };
  SteamUIStore?: {
    MainRunningAppID?: number;
    RunningApps?: readonly { appid?: number; m_gameid?: string; gameid?: string }[];
    WindowStore?: {
      GamepadUIMainWindowInstance?: SteamWindowInstance;
      m_mapOverlayPopupByPID?: { values?(): Iterable<SteamWindowInstance> };
    };
  };
  appStore?: { GetAppOverviewByAppID?(appId: number): { m_gameid?: string; gameid?: string } | undefined };
}

/** How long Steam's own answer to its button gets before the companion's press acts in its place. */
export const PRESS_HOME_WAIT_MS = 350;

/** Stops the Steam button handling. The companion calls the rest for the Xbox button, which Windows keeps for Game
 * Bar on some handhelds: `pressHome` is Steam's button (the theme's own, or Big Picture's Home over a game),
 * `gameBarShown` is Game Bar opening, and `gameHome` handles the double press or the widget's explicit Home button. */
export type SteamButtonHome = (() => void) & {
  pressHome(): string;
  steamMenu(stillMounted: () => boolean): string;
  gameBarShown(foregroundWasSteam: boolean): string;
  gameHome(explicitHome?: boolean): string;
  gameRunning(): boolean;
};

/** Records a failure code; it reaches the companion as one of the host's errors. */
export type SteamButtonLog = (code: string) => void;

function gameIdFor(steam: SteamButtonScope, appId: number | undefined): string | null {
  if (!appId) return null;
  const running = steam.SteamUIStore?.RunningApps?.find((app) => app.appid === appId);
  const overview = steam.appStore?.GetAppOverviewByAppID?.(appId);
  const id = running?.m_gameid ?? running?.gameid ?? overview?.m_gameid ?? overview?.gameid ?? String(appId);
  return id && id !== "0" ? id : null;
}

export function installSteamButtonHome(
  scope: typeof globalThis,
  isActive: () => boolean,
  log: SteamButtonLog,
  timers: Pick<typeof globalThis, "setInterval" | "clearInterval" | "setTimeout"> = globalThis,
  // Lets a game a theme froze run again before its window is raised (gamePause.ts); how long to wait for it, 0 when
  // nothing was frozen. A frozen window does not come up, and Big Picture keeping the focus on the running page
  // sends it back Home (onBigPictureFocus), where the theme freezes the game again.
  thawBeforeRaise: () => number = () => 0,
): SteamButtonHome {
  const steam = scope as unknown as SteamButtonScope;
  const main = () => steam.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance;
  let lastGameRequest = -Infinity;
  let lastPlayerOverlay = -Infinity;
  let menuRequest: { appId: number; at: number } | undefined;

  const activateBigPicture = () => {
    const window = main();
    try {
      window?.GetFocusNavContext?.()?.SetActive?.(true, window.BrowserWindow);
    } catch {
      log("steam_button_focus_failed");
    }
  };
  const reactivateBigPicture = () => {
    for (const delay of REACTIVATE_DELAYS_MS) timers.setTimeout(activateBigPicture, delay);
  };
  // On Windows only SteamUIStore carries the running game; the main window's own field stays undefined.
  const runningAppId = () => main()?.MainRunningAppID || steam.SteamUIStore?.MainRunningAppID
    || steam.SteamUIStore?.RunningApps?.[0]?.appid;
  const runningGameId = () => gameIdFor(steam, runningAppId());

  const showBigPictureHome = (appId: number | undefined) => {
    const gameId = gameIdFor(steam, appId);
    try {
      if (gameId) steam.SteamClient?.Overlay?.SetOverlayState?.(gameId, COMPOSITION_OVERLAY);
      const window = main();
      window?.Navigator?.Home?.();
      // Hybrid themes (Duo, Vida) keep their black launch screen over Big Picture until their own STEAM press goes
      // Home: this Home is that press for them.
      window?.BrowserWindow?.document?.dispatchEvent?.(new Event(HYBRID_HOME_PRESS));
      window?.BrowserWindow?.SteamClient?.Window?.BringToFront?.();
    } catch {
      log("steam_button_home_failed");
    }
    reactivateBigPicture();
  };

  const patched = new Map<SteamWindowInstance, unknown>();
  const patchOverlays = () => {
    const overlays = [...(steam.SteamUIStore?.WindowStore?.m_mapOverlayPopupByPID?.values?.() ?? [])];
    for (const closed of [...patched.keys()]) if (!overlays.includes(closed)) patched.delete(closed);
    for (const overlay of overlays) {
      if (patched.has(overlay)) continue;
      const own = Object.prototype.hasOwnProperty.call(overlay, "OnHomeButtonPressed") ? overlay.OnHomeButtonPressed : undefined;
      const original = overlay.OnHomeButtonPressed;
      if (typeof original !== "function") continue;
      patched.set(overlay, own);
      overlay.OnHomeButtonPressed = function (this: SteamWindowInstance, ...args: unknown[]) {
        if (!isActive()) return original.apply(this, args);
        showBigPictureHome(this.MainRunningAppID);
        return undefined;
      };
    }
  };
  patchOverlays();
  const overlayPoll = timers.setInterval(patchOverlays, OVERLAY_POLL_MS);

  const registrations: (Unregistrable | undefined)[] = [];
  try {
    registrations.push(steam.SteamClient?.Overlay?.RegisterForActivateOverlayRequests?.(() => {
      lastGameRequest = Date.now();
    }));
    registrations.push(steam.SteamClient?.Overlay?.RegisterForOverlayActivated?.((_pid, appId, active, user) => {
      // Opening the menu can itself trigger Steam's activation callback.
      if (menuRequest?.appId === appId) {
        const recent = Date.now() - menuRequest.at < STEAM_HAD_BUTTON_MS;
        menuRequest = undefined;
        if (active && recent) return;
      }
      if (user) lastPlayerOverlay = Date.now();
      if (!active || !user || !isActive() || Date.now() - lastGameRequest < GAME_REQUEST_WINDOW_MS) return;
      showBigPictureHome(appId);
    }));
  } catch {
    log("steam_button_overlay_events_unavailable");
  }

  let stopHistory: (() => void) | undefined;
  let watchedHistory: SteamHistory | undefined;
  const raiseRunningGame = (pathname: string | undefined) => {
    if (!isActive() || !pathname?.startsWith("/apprunning")) return;
    const gameId = runningGameId();
    if (!gameId) return;
    const raise = () => {
      try {
        steam.SteamClient?.Overlay?.SetOverlayState?.(gameId, COMPOSITION_HIDDEN);
        void Promise.resolve(steam.SteamClient?.Apps?.RaiseWindowForGame?.(gameId)).catch(() => log("raise_game_failed"));
        // Windows can refuse Steam the game's window after Game Bar; the companion raises it too (GameWindowRaiser).
        (scope as unknown as Record<string, ((payload: string) => void) | undefined>)[RAISE_GAME_BINDING]?.(gameId);
      } catch {
        log("raise_game_failed");
      }
    };
    const wait = thawBeforeRaise();
    if (wait > 0) timers.setTimeout(raise, wait);
    else raise();
  };
  const keepControllerOnBigPicture = () => {
    const window = main();
    if (!isActive() || !window?.BrowserWindow?.document?.hasFocus?.()) return;
    if (window.m_history?.location?.pathname?.startsWith("/apprunning")) return;
    const focused = window.m_CompositionStateStore?.GetCurrentlyFocusedAppidSubscribableValue?.()?.Value;
    if (focused === undefined || focused === STEAM_UI_APPID) return;
    const gameId = runningGameId();
    if (!gameId) return;
    try {
      steam.SteamClient?.Overlay?.SetOverlayState?.(gameId, COMPOSITION_OVERLAY);
    } catch {
      log("steam_input_overlay_failed");
    }
    reactivateBigPicture();
  };

  // Big Picture taking focus while it shows the running game's page means the player came back to it (Game Bar,
  // Alt+Tab): that page is only Steam's logo, so it goes Home as with the Steam button. Resuming and launching keep
  // Big Picture's focus and never send this event.
  let pendingMenu: (() => void) | undefined;
  const onBigPictureFocus = () => {
    pendingMenu?.();
    const window = main();
    if (isActive() && window?.m_history?.location?.pathname?.startsWith("/apprunning")) {
      const appId = window.MainRunningAppID ?? steam.SteamUIStore?.RunningApps?.[0]?.appid;
      if (appId) {
        showBigPictureHome(appId);
        return;
      }
    }
    keepControllerOnBigPicture();
  };

  let watchedWindow: SteamWindowInstance["BrowserWindow"];
  const watchSteamWindow = () => {
    const window = main()?.BrowserWindow;
    if (window && window !== watchedWindow) {
      watchedWindow?.removeEventListener("focus", onBigPictureFocus);
      watchedWindow = window;
      window.addEventListener("focus", onBigPictureFocus);
    }
    keepControllerOnBigPicture();
    const history = main()?.m_history;
    if (!history || history === watchedHistory) return;
    stopHistory?.();
    watchedHistory = history;
    stopHistory = history.listen?.((location) => {
      raiseRunningGame(location.pathname);
      keepControllerOnBigPicture();
    });
  };
  watchSteamWindow();
  const windowPoll = timers.setInterval(watchSteamWindow, OVERLAY_POLL_MS);

  // On some Windows handhelds (ROG Xbox Ally X, Gaming Services 39.118) Windows keeps the Xbox button for Game Bar
  // and Steam never sees it, so no theme could leave a game. Panel's Game Bar widget hears Game Bar open and the
  // companion presses Home here: over a game Big Picture comes back Home as with the overlay's button; with Big
  // Picture in front, the theme's own Steam button answers (Vida: out of an app, then to the bubbles). Where Steam
  // also got the button, its answer comes first and moves the page or Big Picture: this one then stands down.
  const pressHome = (): string => {
    if (!isActive()) return "inactive";
    const window = main();
    if (!window) return "no_window";
    const before = `${window.m_history?.location?.pathname}|${window.BrowserWindow?.document?.hidden}`;
    timers.setTimeout(() => {
      const current = main();
      if (!current || !isActive()) return;
      if (`${current.m_history?.location?.pathname}|${current.BrowserWindow?.document?.hidden}` !== before) return;
      const doc = current.BrowserWindow?.document;
      const bigPictureInFront = doc?.hidden !== true && doc?.hasFocus?.() === true;
      const running = runningAppId();
      if (!bigPictureInFront && running) {
        showBigPictureHome(running);
        return;
      }
      try {
        current.OnHomeButtonPressed?.();
      } catch {
        log("steam_button_press_failed");
      }
    }, PRESS_HOME_WAIT_MS);
    return "scheduled";
  };

  // Game Bar can return focus after its close notification. Only the same Big Picture window may take the press.
  const steamMenu = (stillMounted: () => boolean): string => {
    const current = main();
    const doc = current?.BrowserWindow?.document;
    if (!current?.OnHomeButtonPressed || !doc || doc.hidden) return "no_window";
    const path = current.m_history?.location?.pathname;
    const press = () => {
      pendingMenu = undefined;
      if (!stillMounted() || current !== main() || current.m_history?.location?.pathname !== path || !doc.hasFocus()) return;
      if (Date.now() - lastPlayerOverlay < STEAM_HAD_BUTTON_MS || current.MenuStore?.GetOpenSideMenu?.() === 1) return;
      try {
        current.OnHomeButtonPressed?.();
      } catch {
        log("steam_button_press_failed");
      }
    };
    if (doc.hasFocus()) {
      press();
    } else {
      pendingMenu = press;
      timers.setTimeout(() => { if (pendingMenu === press) pendingMenu = undefined; }, 1_000);
    }
    return "steam_menu";
  };

  // A hybrid launch screen stands for the game it is loading, which may already be running behind it.
  const launchScreenUp = () => {
    try {
      const screen = main()?.BrowserWindow?.document?.querySelector?.(HYBRID_LAUNCH_SCREEN);
      return Boolean(screen && !(screen as HTMLElement).hidden);
    } catch {
      return false;
    }
  };
  const gameBarShown = (foregroundWasSteam: boolean): string => {
    pendingMenu = undefined;
    if (!isActive()) return "inactive";
    return (!foregroundWasSteam || launchScreenUp()) && runningAppId() ? "game" : "none";
  };

  const gameHome = (explicitHome = false): string => {
    if (!isActive()) return "inactive";
    if (Date.now() - lastPlayerOverlay < STEAM_HAD_BUTTON_MS) return "steam_had_button";
    const running = runningAppId();
    if (!running) return pressHome();
    if (!explicitHome) {
      // Only a theme that opened the game's own overlay may cancel the default Home action.
      try {
        const doc = main()?.BrowserWindow?.document;
        menuRequest = { appId: running, at: Date.now() };
        if (doc?.dispatchEvent?.(new Event("pdc-game-menu", { cancelable: true })) === false) return "game_menu";
      } catch {
        log("steam_game_menu_failed");
      }
      menuRequest = undefined;
    }
    showBigPictureHome(running);
    return "game_home";
  };

  const stop = () => {
    pendingMenu = undefined;
    timers.clearInterval(overlayPoll);
    timers.clearInterval(windowPoll);
    stopHistory?.();
    watchedWindow?.removeEventListener("focus", onBigPictureFocus);
    for (const registration of registrations) {
      try {
        registration?.unregister?.();
      } catch {
        // Steam already dropped it.
      }
    }
    for (const [overlay, own] of patched) {
      if (own === undefined) delete overlay.OnHomeButtonPressed;
      else overlay.OnHomeButtonPressed = own as SteamWindowInstance["OnHomeButtonPressed"];
    }
    patched.clear();
  };
  return Object.assign(stop, { pressHome, steamMenu, gameBarShown, gameHome, gameRunning: () => Boolean(runningAppId()) });
}
