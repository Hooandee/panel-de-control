/** Steam's own window (Big Picture) reports this app id when it is in front of a running game. */
const STEAM_APPID = 769;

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

function focusedAppid(event: unknown): number | null {
  const appid = (event as { focusedApp?: { appid?: unknown } } | null)?.focusedApp?.appid;
  return typeof appid === "number" ? appid : null;
}

export function createSteamFocusPort(read: () => SteamUiFocus | undefined = steamUi): FocusPort {
  return {
    subscribe(listener) {
      let last: boolean | null = null;
      let registration: { unregister?: () => void } | undefined;
      try {
        registration = read()?.RegisterForFocusChangeEvents?.((event) => {
          const appid = focusedAppid(event);
          if (appid === null) return;
          const front = appid === STEAM_APPID;
          if (front === last) return;
          last = front;
          listener(front);
        });
      } catch {
        registration = undefined;
      }
      return () => {
        try {
          registration?.unregister?.();
        } catch {
          /* Steam already gone */
        }
      };
    },
  };
}
