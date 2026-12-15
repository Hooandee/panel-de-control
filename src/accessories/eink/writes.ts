// Every change to the faceplate's settings goes through here, wherever it is asked for: the menu,
// the editor, the engine. One at a time and in the order they were asked for, so two that cross
// cannot answer the wrong way round, and so a poll can tell whether anything was being written.

import { setEInkPrefs } from "../../api";

type Changes = Parameters<typeof setEInkPrefs>[0];
type Answer = Awaited<ReturnType<typeof setEInkPrefs>>;

let queue: Promise<unknown> = Promise.resolve();
let asked = 0;
let answered = 0;

/** Writes the settings after whatever was already being written, and says which write this was. */
export function writePrefs(changes: Changes): Promise<{ id: number; result: Answer }> {
  const id = ++asked;
  const job = queue
    .then(() => setEInkPrefs(changes))
    .then((result) => {
      if (id > answered) answered = id;
      return { id, result };
    }, (error) => {
      if (id > answered) answered = id;
      throw error;
    });
  queue = job.catch(() => undefined);
  return job;
}

/** Whether every write asked for has been answered: a poll is only believable while it is true. */
export const writesSettled = (): boolean => asked === answered;

/** How many writes have been asked for, to tell an answer about the settings from an older one. */
export const writesAsked = (): number => asked;
