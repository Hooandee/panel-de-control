import { findModuleChild } from "@decky/ui";
import { type FC, useCallback, useEffect, useRef, useState } from "react";

/** Steam's own composition levels; `Notification` keeps Steam's window drawn over a running game. */
export enum UIComposition {
  Hidden = 0,
  Notification = 1,
  Overlay = 2,
  Opaque = 3,
  OverlayKeyboard = 4,
}

type CompositionHook = (composition: UIComposition) => { releaseComposition: () => void };

type CompositionStore = {
  AddMinimumCompositionStateRequest: (composition: UIComposition, name: string) => void;
  ChangeMinimumCompositionStateRequest: (from: UIComposition, to: UIComposition, name: string) => void;
  RemoveMinimumCompositionStateRequest: (composition: UIComposition, name: string) => void;
};

const REQUEST_NAME = "PanelDeControl";

let cached: CompositionHook | null | undefined;

// Steam's toast layer requests gamescope composition through this hook; matched by the three
// SteamClient calls it makes, the same way decky-steam-pip (BSD-3-Clause) finds it.
function moduleHook(): CompositionHook | null {
  try {
    return findModuleChild((module: Record<string, unknown>) => {
      if (typeof module !== "object" || !module) return undefined;
      for (const key in module) {
        const candidate = module[key];
        if (typeof candidate !== "function") continue;
        const source = candidate.toString();
        if (
          source.includes("AddMinimumCompositionStateRequest")
          && source.includes("ChangeMinimumCompositionStateRequest")
          && source.includes("RemoveMinimumCompositionStateRequest")
          && !source.includes("m_mapCompositionStateRequests")
        ) return candidate;
      }
      return undefined;
    }) ?? null;
  } catch {
    return null;
  }
}

function mainWindowStore(): CompositionStore | null {
  const store = (globalThis as { SteamUIStore?: { WindowStore?: { GamepadUIMainWindowInstance?: { CompositionStateStore?: Partial<CompositionStore> } } } })
    .SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.CompositionStateStore;
  return typeof store?.AddMinimumCompositionStateRequest === "function"
    && typeof store.ChangeMinimumCompositionStateRequest === "function"
    && typeof store.RemoveMinimumCompositionStateRequest === "function"
    ? store as CompositionStore : null;
}

// The Steam beta (Vite) keeps that hook inside its bundle where module searches cannot reach it; it does the
// same requests on the main window's composition store, which stays reachable.
function storeHook(store: CompositionStore): CompositionHook {
  return function useMainWindowComposition(composition) {
    const current = useRef<UIComposition | null>(null);
    const [released, setReleased] = useState(false);
    useEffect(() => {
      if (released) return;
      if (current.current === null) store.AddMinimumCompositionStateRequest(composition, REQUEST_NAME);
      else store.ChangeMinimumCompositionStateRequest(current.current, composition, REQUEST_NAME);
      current.current = composition;
    }, [composition, released]);
    useEffect(() => () => {
      if (current.current !== null) store.RemoveMinimumCompositionStateRequest(current.current, REQUEST_NAME);
    }, []);
    const releaseComposition = useCallback(() => {
      if (released || current.current === null) return;
      setReleased(true);
      store.RemoveMinimumCompositionStateRequest(current.current, REQUEST_NAME);
      current.current = null;
    }, [released]);
    return { releaseComposition };
  };
}

function compositionHook(): CompositionHook | null {
  if (cached) return cached;
  if (cached === undefined) cached = moduleHook();
  if (cached) return cached;
  // Steam's main window can still be starting: look again next time instead of giving up.
  const store = mainWindowStore();
  if (store) cached = storeHook(store);
  return cached;
}

export function canDrawOverGames(): boolean {
  return compositionHook() !== null;
}

const Request: FC<{ hook: CompositionHook; level: UIComposition }> = ({ hook, level }) => {
  hook(level);
  return null;
};

/**
 * Mount while something must stay visible over a game; unmounting releases the request.
 * `Notification` only draws: touch and controller keep going to the game. `Overlay` also takes
 * the controller from the game, as Steam's own menus do.
 */
export const OverGameComposition: FC<{ level?: UIComposition }> = ({ level = UIComposition.Notification }) => {
  const hook = compositionHook();
  return hook ? <Request hook={hook} level={level} /> : null;
};
