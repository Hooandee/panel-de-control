import { useCallback, useRef } from "react";

/**
 * A stable handler that always runs the latest render's function. Steam keeps the gamepad
 * handlers a Focusable had when it registered, so a plain closure would act on old state.
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function useLive<A extends any[], R>(fn: (...args: A) => R): (...args: A) => R {
  const latest = useRef(fn);
  latest.current = fn;
  return useCallback((...args: A) => latest.current(...args), []);
}
