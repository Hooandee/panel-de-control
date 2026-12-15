// What the menu knows about the faceplate, and the one queue every change to its settings goes
// through, wherever it is asked for: the menu, the editor, the engine.

import { useCallback, useEffect, useRef, useState } from "react";

import { getEInkState, setEInkPrefs, type EInkDesign, type EInkState } from "../../api";
import { einkDesigns } from "./designs";

type Changes = Parameters<typeof setEInkPrefs>[0];
type Answer = Awaited<ReturnType<typeof setEInkPrefs>>;

const POLL_MS = 3000;

let queue: Promise<unknown> = Promise.resolve();
let asked = 0;
let answered = 0;

/** Writes the settings after whatever was already being written. */
export function writePrefs(changes: Changes): Promise<Answer> {
  asked += 1;
  const mine = asked;
  const job = queue.then(() => setEInkPrefs(changes)).finally(() => { answered = Math.max(answered, mine); });
  queue = job.catch(() => undefined);
  return job;
}

/**
 * The faceplate's state, polled, with the writes the menu makes. An answer is only worth showing
 * if it is newer than what is on screen: a poll that left while something was being written, or
 * that crossed another poll, would otherwise put a setting back as it was for a few seconds.
 */
export function useEInkState() {
  const [state, setState] = useState<EInkState | null>(null);
  const [designs, setDesigns] = useState<EInkDesign[]>([]);
  const [failed, setFailed] = useState(false);
  const [writeFailed, setWriteFailed] = useState(false);
  const polled = useRef(0);
  const heard = useRef(0);
  const settled = useRef<Promise<unknown>>(Promise.resolve());

  const refresh = useCallback(() => {
    const quiet = asked === answered;
    const at = asked;
    const id = (polled.current += 1);
    void getEInkState().then((value) => {
      if (!quiet || asked !== at || asked !== answered || id <= heard.current) return;
      heard.current = id;
      setState(value);
      setFailed(false);
    }).catch(() => setFailed(true));
    void einkDesigns().then(setDesigns).catch(() => undefined);
  }, []);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, POLL_MS);
    return () => clearInterval(timer);
  }, [refresh]);

  const update = useCallback((changes: Changes) => {
    const job = writePrefs(changes).then((result) => {
      // A setting the backend could not write is a setting that will be back as it was.
      if (!result.ok) return setWriteFailed(true);
      heard.current = polled.current;
      setState(result as unknown as EInkState);
      setWriteFailed(false);
    }).catch(() => setWriteFailed(true));
    settled.current = job;
    return job;
  }, []);

  return { state, designs, failed, writeFailed, refresh, update, settled };
}
