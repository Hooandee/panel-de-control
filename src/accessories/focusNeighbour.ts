import { getQamDocument } from "../qamDocument";
import { createThemeNavigationAccess } from "../themes/runtime/navigationAccess";

const focusNav = createThemeNavigationAccess({ allowInactiveContext: true });

/** A tile is found again by this label after the menu is rebuilt, so renaming it must not change it. */
export const tileKey = (kind: string, id: string): string => `${kind}:${id}`;

/**
 * The tile that was thrown away was the dialog's opener, so Steam would drop the gamepad on the
 * menu's tabs: the focus goes to its neighbour once the reopened menu has drawn it.
 */
export function focusSoon(label: string): void {
  const deadline = Date.now() + 2000;
  const attempt = () => {
    const doc = getQamDocument();
    const target = Array.from(doc?.querySelectorAll<HTMLElement>(".pdc-root .Focusable") ?? [])
      .find((element) => (element.getAttribute("aria-label") || element.textContent || "").trim() === label);
    if (target) {
      focusNav.focus(target);
      if (target.classList.contains("gpfocus")) return;
    }
    if (Date.now() < deadline) window.setTimeout(attempt, 50);
  };
  window.setTimeout(attempt, 0);
}
