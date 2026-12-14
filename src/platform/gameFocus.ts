/** Steam's own window (Big Picture) reports this app id when it is in front of a running game. */
export const STEAM_APPID = 769;
/** How often Steam's route is read while Steam holds the focus. */
const ROUTE_POLL_MS = 200;

interface SteamUiFocus {
  RegisterForFocusChangeEvents?: (callback: (event: unknown) => void) => { unregister?: () => void } | undefined;
}

export interface FocusPort {
  subscribe(listener: (steamInFront: boolean) => void): () => void;
}

function steamUi(): SteamUiFocus | undefined {
  try {
    return (globalThis as unknown as { SteamClient?: { System?: { UI?: SteamUiFocus } } }).SteamClient?.System?.UI;
  } catch {
    return undefined;
  }
}

/** Over a running game Steam's own page stays on this route, also while a side menu (quick access, main menu) is open
 *  beside the game; the library and the game's page have routes of their own. */
const GAME_ROUTE = "/apprunning";

function onGameRoute(): boolean {
  try {
    const main = (globalThis as unknown as { SteamUIStore?: { WindowStore?: { GamepadUIMainWindowInstance?: {
      m_locationPathname?: string;
      BrowserWindow?: Window;
    } } } }).SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance;
    if (!main?.m_locationPathname?.startsWith(GAME_ROUTE)) return false;
    // Exit confirmations keep /apprunning, but the HUD would cover their actions.
    return !main.BrowserWindow?.document.querySelector(".FullModalOverlay .ModalOverlayContent.active .GenericDialogBase");
  } catch {
    return false;
  }
}

function focusedAppid(event: unknown): number | null {
  const appid = (event as { focusedApp?: { appid?: unknown } } | null)?.focusedApp?.appid;
  return typeof appid === "number" ? appid : null;
}

/**
 * Steam in front of the game. Steam's window also takes the focus for a side menu opened over the game, which stays on
 * screen beside it: that does not count, so the HUD stays up while it is tuned from the quick access menu. The route is
 * read again while Steam holds the focus, since from the menu the user can go on to the library.
 */
export function createSteamFocusPort(read: () => SteamUiFocus | undefined = steamUi, gameRoute: () => boolean = onGameRoute): FocusPort {
  return {
    subscribe(listener) {
      let last: boolean | null = null;
      let timer: ReturnType<typeof setTimeout> | null = null;
      let registration: { unregister?: () => void } | undefined;
      const report = (front: boolean) => {
        if (front === last) return;
        last = front;
        listener(front);
      };
      const cancel = () => { if (timer !== null) clearTimeout(timer); timer = null; };
      const follow = () => {
        report(!gameRoute());
        timer = setTimeout(follow, ROUTE_POLL_MS);
      };
      try {
        registration = read()?.RegisterForFocusChangeEvents?.((event) => {
          const appid = focusedAppid(event);
          if (appid === null) return;
          cancel();
          if (appid === STEAM_APPID) follow();
          else report(false);
        });
      } catch {
        registration = undefined;
      }
      return () => {
        cancel();
        try {
          registration?.unregister?.();
        } catch {
          /* Steam already gone */
        }
      };
    },
  };
}

interface Subscribable { Value?: unknown; Subscribe?(listener: (value: unknown) => void): { Unregister?(): void } | undefined }
interface CompositionStore { GetCurrentlyFocusedAppidSubscribableValue?(): Subscribable | undefined }

export function focusedAppValue(): Subscribable | null {
  try {
    const store = (globalThis as { SteamUIStore?: { WindowStore?: { GamepadUIMainWindowInstance?: { m_CompositionStateStore?: CompositionStore } } } })
      .SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.m_CompositionStateStore;
    return store?.GetCurrentlyFocusedAppidSubscribableValue?.() ?? null;
  } catch {
    return null;
  }
}

export function subscribeAppFocus(listener: (value: unknown) => void): () => void {
  try {
    const subscription = focusedAppValue()?.Subscribe?.(listener);
    if (subscription?.Unregister) return () => {
      try { subscription.Unregister?.(); } catch { /* Steam already closed the window. */ }
    };
  } catch {
    // The composition store can be replaced while Steam rebuilds its window.
  }
  const timer = setInterval(() => listener(focusedAppValue()?.Value), 1000);
  return () => clearInterval(timer);
}
