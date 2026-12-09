import { useCallback, useMemo, useReducer, useRef } from "react";

export type Next<T> = T | ((previous: T) => T);

export interface EditHistory<T> {
  /** The current value. */
  present: T;
  /** Records the present as an undo step and makes `next` the present (clears redo). Inside a transaction it only replaces. */
  push: (next: Next<T>) => void;
  /** Changes the present without recording a step: continuous drags, previews. */
  replace: (next: Next<T>) => void;
  /** Opens a transaction: every `push`/`replace` until `commit` is one undo step. */
  begin: () => void;
  /** Closes the transaction as a single step (none when nothing changed). */
  commit: () => void;
  /** Closes the transaction restoring the value it started from. */
  cancel: () => void;
  undo: () => void;
  redo: () => void;
  /** Starts over from `value` (or the initial value) with no steps. */
  reset: (value?: T) => void;
  canUndo: boolean;
  canRedo: boolean;
  /** The present is the value the history started from (or was last reset to): every change has been undone. */
  pristine: boolean;
}

interface Store<T> {
  present: T;
  past: T[];
  future: T[];
  tx: { base: T } | null;
  origin: T;
}

function resolve<T>(next: Next<T>, previous: T): T {
  return typeof next === "function" ? (next as (p: T) => T)(previous) : next;
}

/**
 * Undo/redo over immutable values. Handlers read the live store, so several calls in one tick
 * (pointer moves between renders) never act on a stale value. `limit` caps the undo steps.
 */
export function useEditHistory<T>(initial: T | (() => T), { limit = 30 }: { limit?: number } = {}): EditHistory<T> {
  const store = useRef<Store<T> | null>(null);
  if (!store.current) {
    const value = typeof initial === "function" ? (initial as () => T)() : initial;
    store.current = { present: value, past: [], future: [], tx: null, origin: value };
  }
  const first = useRef(store.current.present);
  const [, bump] = useReducer((n: number) => n + 1, 0);

  const record = useCallback((s: Store<T>, value: T) => {
    s.past = [...s.past, value].slice(-Math.max(1, limit));
    s.future = [];
  }, [limit]);

  const api = useMemo(() => {
    const s = store.current!;
    return {
      push: (next: Next<T>) => {
        const value = resolve(next, s.present);
        if (!s.tx) record(s, s.present);
        s.present = value;
        bump();
      },
      replace: (next: Next<T>) => {
        s.present = resolve(next, s.present);
        if (!s.tx) s.future = [];
        bump();
      },
      begin: () => { if (!s.tx) s.tx = { base: s.present }; },
      commit: () => {
        if (!s.tx) return;
        const { base } = s.tx;
        s.tx = null;
        if (!Object.is(base, s.present)) record(s, base);
        bump();
      },
      cancel: () => {
        if (!s.tx) return;
        s.present = s.tx.base;
        s.tx = null;
        bump();
      },
      undo: () => {
        if (s.tx) return;
        const previous = s.past[s.past.length - 1];
        if (s.past.length === 0) return;
        s.past = s.past.slice(0, -1);
        s.future = [...s.future, s.present];
        s.present = previous;
        bump();
      },
      redo: () => {
        if (s.tx || s.future.length === 0) return;
        const following = s.future[s.future.length - 1];
        s.future = s.future.slice(0, -1);
        s.past = [...s.past, s.present];
        s.present = following;
        bump();
      },
      reset: (value?: T) => {
        s.present = value === undefined ? first.current : value;
        s.origin = s.present;
        s.past = [];
        s.future = [];
        s.tx = null;
        bump();
      },
    };
  }, [record]);

  const s = store.current;
  return { present: s.present, canUndo: s.past.length > 0 && !s.tx, canRedo: s.future.length > 0 && !s.tx, pristine: Object.is(s.present, s.origin), ...api };
}
