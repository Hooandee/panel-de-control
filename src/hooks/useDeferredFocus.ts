import { useEffect, type RefObject } from "react";
import { createThemeNavigationAccess } from "../themes/runtime/navigationAccess";

const navigation = createThemeNavigationAccess({ allowInactiveContext: true });
const RETRY_MS = 50;

/** Gives gamepad focus to `target` once `active`, a tick later so Steam has finished the activation that led here.
 *  `onFocused` runs only when focus really moved; a refused focus is retried once. */
export function useDeferredFocus(target: RefObject<HTMLElement | null>, active: boolean, onFocused?: (element: HTMLElement) => void) {
  useEffect(() => {
    if (!active) return;
    let timer = 0;
    const attempt = (retry: boolean) => {
      const element = target.current;
      if (!element?.isConnected) return;
      if (navigation.focus(element)) onFocused?.(element);
      else if (retry) timer = window.setTimeout(() => attempt(false), RETRY_MS);
    };
    timer = window.setTimeout(() => attempt(true), 0);
    return () => window.clearTimeout(timer);
  }, [active]);
}
