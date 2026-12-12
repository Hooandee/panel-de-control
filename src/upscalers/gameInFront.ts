import { useEffect, useState } from "react";

import { focusedAppValue, STEAM_APPID } from "../platform/gameFocus";

/** Whether the game, not Steam's interface, is what gamescope shows; unknown counts as in front. */
export function useGameInFront(): boolean {
  const [front, setFront] = useState(() => focusedAppValue()?.Value !== STEAM_APPID);
  useEffect(() => {
    const value = focusedAppValue();
    if (!value) return;
    const update = (next: unknown) => setFront(next !== STEAM_APPID);
    update(value.Value);
    const subscription = value.Subscribe?.(update);
    if (subscription?.Unregister) return () => subscription.Unregister?.();
    const timer = window.setInterval(() => update(value.Value), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return front;
}
