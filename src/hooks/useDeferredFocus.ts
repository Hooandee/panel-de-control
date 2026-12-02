import { useEffect, type RefObject } from "react";
import { createThemeNavigationAccess } from "../themes/runtime/navigationAccess";

const navigation = createThemeNavigationAccess({ allowInactiveContext: true });

/** Gives gamepad focus to `target` once `active`, a tick later so Steam has finished the activation that led here. */
export function useDeferredFocus(target: RefObject<HTMLElement | null>, active: boolean, onFocused?: (element: HTMLElement) => void) {
  useEffect(() => {
    if (!active) return;
    const timer = window.setTimeout(() => {
      const element = target.current;
      if (!element?.isConnected) return;
      navigation.focus(element);
      onFocused?.(element);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [active]);
}
