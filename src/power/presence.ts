import { createContext, useContext, useEffect } from "react";

import type { PowerKind } from "./tabsApi";

export const PowerPresence = createContext<(kind: PowerKind, present: boolean) => void>(() => {});

/** A power-aware block says whether this machine really shows it, so the tabs never frame nothing. */
export function usePowerPresence(kind: PowerKind, present: boolean): void {
  const report = useContext(PowerPresence);
  useEffect(() => {
    report(kind, present);
    return () => report(kind, false);
  }, [report, kind, present]);
}
