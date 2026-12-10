/** Steam's own window (Big Picture) reports this app id when it is in front of a running game. */
const STEAM_APPID = 769;
/** The side menus take focus a moment after Steam reports it, and give it back the same way. */
const MENU_SETTLE_MS = 200;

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

/** Which side menu (main menu, quick access) is open over the screen: 0 when none. */
function openSideMenu(): number {
  try {
    const store = (globalThis as unknown as { SteamUIStore?: { WindowStore?: { GamepadUIMainWindowInstance?: { MenuStore?: { GetOpenSideMenu?(): number } } } } }).SteamUIStore;
    return store?.WindowStore?.GamepadUIMainWindowInstance?.MenuStore?.GetOpenSideMenu?.() ?? 0;
  } catch {
    return 0;
  }
}

function focusedAppid(event: unknown): number | null {
  const appid = (event as { focusedApp?: { appid?: unknown } } | null)?.focusedApp?.appid;
  return typeof appid === "number" ? appid : null;
}

/**
 * Steam in front of the game. A side menu (quick access, main menu) also takes the focus, but the game stays on screen
 * beside it: that does not count, so the HUD stays up while it is tuned from the quick access menu.
 */
export function createSteamFocusPort(read: () => SteamUiFocus | undefined = steamUi, sideMenu: () => number = openSideMenu): FocusPort {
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
      // Steam took the focus: in front unless a side menu is what took it; once that menu closes with Steam still in
      // focus (it went on to the library), Steam is in front after all.
      const settle = () => {
        timer = setTimeout(() => {
          timer = null;
          if (sideMenu()) settle();
          else report(true);
        }, MENU_SETTLE_MS);
      };
      try {
        registration = read()?.RegisterForFocusChangeEvents?.((event) => {
          const appid = focusedAppid(event);
          if (appid === null) return;
          cancel();
          if (appid === STEAM_APPID) settle();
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
