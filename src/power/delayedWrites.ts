import { useEffect, useRef, useState } from "react";
import type { PowerKind } from "./tabsApi";

const DELAY_MS = 200;

type Scope = "global" | "game";
const resets = new Map<PowerKind, Set<(scope: Scope) => void>>();

/** Tells when a block goes back to someone else's values: an edit to it still waiting must not undo that. */
export function onPowerReset(kind: PowerKind, drop: (scope: Scope) => void): () => void {
  const drops = resets.get(kind) ?? new Set();
  resets.set(kind, drops.add(drop));
  return () => { drops.delete(drop); };
}
export function resetPowerBlock(kind: PowerKind, scope: Scope): void {
  for (const drop of [...resets.get(kind) ?? []]) drop(scope);
}

/** Writes that wait for a drag to settle, one per control. */
export function delayedWrites() {
  const waiting = new Map<string, { timer: ReturnType<typeof setTimeout>; write: () => void }>();
  const cancel = () => {
    for (const { timer } of waiting.values()) clearTimeout(timer);
    waiting.clear();
  };
  return {
    schedule(control: string, write: () => void) {
      clearTimeout(waiting.get(control)?.timer);
      const timer = setTimeout(() => {
        waiting.delete(control);
        write();
      }, DELAY_MS);
      waiting.set(control, { timer, write });
    },
    cancel,
    drop(control: string) {
      clearTimeout(waiting.get(control)?.timer);
      waiting.delete(control);
    },
    /** What is being edited changed: whatever still waits goes out now, to where it was meant. */
    send() {
      const writes = [...waiting.values()];
      cancel();
      for (const { write } of writes) write();
    },
    get pending() { return waiting.size > 0; },
  };
}

/** Another game drops what waits; another tab or profile of the same game sends it first. */
export function useDelayedWrites(appid: string | null | undefined, target: string, kind?: PowerKind) {
  const [writes] = useState(delayedWrites);
  const last = useRef({ appid, target });
  useEffect(() => {
    if (last.current.appid !== appid) writes.cancel();
    else if (last.current.target !== target) writes.send();
    last.current = { appid, target };
  }, [writes, appid, target]);
  useEffect(() => kind && onPowerReset(kind, writes.cancel), [writes, kind]);
  // Closing the menu right after a change does not undo it.
  useEffect(() => writes.send, [writes]);
  return writes;
}
