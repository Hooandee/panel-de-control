import { useEffect, useRef, useState } from "react";

const DELAY_MS = 200;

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
export function useDelayedWrites(appid: string | null | undefined, target: string) {
  const [writes] = useState(delayedWrites);
  const last = useRef({ appid, target });
  useEffect(() => {
    if (last.current.appid !== appid) writes.cancel();
    else if (last.current.target !== target) writes.send();
    last.current = { appid, target };
  }, [writes, appid, target]);
  // Closing the menu right after a change does not undo it.
  useEffect(() => writes.send, [writes]);
  return writes;
}
