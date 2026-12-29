import { createContext, useContext, useEffect } from "react";

import type { PowerKind } from "./tabsApi";

/** Every block of the view a card is in. */
export const ShownBlocks = createContext<string[]>([]);

/** Auto-TDP can be on screen without the watts. */
export type PowerPresent = Partial<Record<PowerKind | "auto", boolean>>;

export const PowerPresence = createContext<(kind: keyof PowerPresent, present: boolean) => void>(() => {});

/** A power-aware block says whether this machine really shows it, so the tabs never frame nothing. */
export function usePowerPresence(kind: keyof PowerPresent, present: boolean): void {
  const report = useContext(PowerPresence);
  useEffect(() => {
    report(kind, present);
    return () => report(kind, false);
  }, [report, kind, present]);
}
