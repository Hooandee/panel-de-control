import { FC, ReactNode, CSSProperties, useEffect, useRef, useState } from "react";
import { Focusable } from "@decky/ui";
import { createThemeNavigationAccess } from "../themes/runtime/navigationAccess";
import { theme } from "../theme";

const navigation = createThemeNavigationAccess({ allowInactiveContext: true });

// Steam's default ring is too subtle on our custom-styled cards, so we draw an
// explicit accent ring on gamepad focus (accent token → follows the accent).
const focusRing = () => `inset 0 0 0 1px ${theme.color.accent}, 0 0 0 2px ${theme.color.accent}`;

/** Card-styled Focusable with a clear focus ring. Focus only paints the ring (box-shadow): it never scales or
 *  resizes the row, so the list does not shift under the cursor. `emphasized` gives a resting
 *  accent-tinted outline (the "jugando ahora" card). */
export const FocusableCard: FC<{
  onActivate: () => void;
  emphasized?: boolean;
  /** Takes gamepad focus when it mounts and scrolls into view (returning to a list from the page opened from it). */
  focusOnMount?: boolean;
  onFocusRestored?: () => void;
  style?: CSSProperties;
  children: ReactNode;
}> = ({ onActivate, emphasized, focusOnMount, onFocusRestored, style, children }) => {
  const [focused, setFocused] = useState(false);
  const element = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!focusOnMount) return;
    const timer = window.setTimeout(() => {
      const target = element.current;
      if (!target?.isConnected) return;
      navigation.focus(target);
      target.scrollIntoView?.({ block: "nearest" });
      onFocusRestored?.();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [focusOnMount]);
  const resting = emphasized ? `inset 0 0 0 1px ${theme.color.accent}66` : theme.card.boxShadow;
  return (
    <Focusable
      ref={element}
      onActivate={onActivate}
      onClick={onActivate}
      onGamepadFocus={() => setFocused(true)}
      onGamepadBlur={() => setFocused(false)}
      style={{
        ...theme.card,
        display: "flex",
        alignItems: "center",
        gap: theme.space.md,
        padding: `${theme.space.sm}px ${theme.space.md}px`,
        cursor: "pointer",
        transition: "box-shadow 120ms ease",
        boxShadow: focused ? focusRing() : resting,
        ...style,
      }}
    >
      {children}
    </Focusable>
  );
};
