import { useEffect, useState } from "react";

import { focusedAppValue, STEAM_APPID, subscribeAppFocus } from "../platform/gameFocus";

/** Whether the game, not Steam's interface, is what gamescope shows; unknown counts as in front. */
export function useGameInFront(): boolean {
  const [front, setFront] = useState(() => focusedAppValue()?.Value !== STEAM_APPID);
  useEffect(() => subscribeAppFocus((next) => setFront(next !== STEAM_APPID)), []);
  return front;
}
