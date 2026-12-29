import { showModal as showDeckyModal } from "@decky/ui";

import { getQamDocument } from "../qamDocument";
import { trackProductEvent } from "../system/productAnalytics";
import { createThemeNavigationAccess } from "../themes/runtime/navigationAccess";

const gamepadNavigation = createThemeNavigationAccess({ allowInactiveContext: true });
const RETURN_RETRY_MS = 50;
const RETURN_WINDOW_MS = 2000;

// A control whose text changes inside its own modal (a theme's state) names itself with a stable key.
function controlLabel(element: Element): string {
  return (element.getAttribute("data-pdc-return-key") || element.getAttribute("aria-label") || element.getAttribute("title") || element.textContent || "").trim();
}

// Steam closes the QAM under a modal and reopens it afterwards, which remounts the
// panel: the opener is usually a fresh node by then, found again by its label.
function findOpener(doc: Document, opener: HTMLElement, label: string): HTMLElement | null {
  if (opener.isConnected) return opener;
  if (!label) return null;
  return Array.from(doc.querySelectorAll<HTMLElement>(".pdc-root .Focusable"))
    .find((element) => controlLabel(element) === label) ?? null;
}

// The reopened QAM registers its navigation tree a moment after the modal closes,
// later still with a game running; retry until the control really holds focus.
function returnFocus(doc: Document, opener: HTMLElement, label: string): void {
  const view = doc.defaultView;
  if (!view) return;
  const deadline = Date.now() + RETURN_WINDOW_MS;
  const attempt = () => {
    const current = getQamDocument() ?? doc;
    const target = findOpener(current, opener, label);
    const moved = current.querySelector(".pdc-root .gpfocus");
    if (moved && moved !== target) return;
    if (target) {
      gamepadNavigation.focus(target);
      if (target.classList.contains("gpfocus")) return;
    }
    if (Date.now() < deadline) view.setTimeout(attempt, RETURN_RETRY_MS);
  };
  view.setTimeout(attempt, 0);
}

// Decky's own defaults when a caller passes no props.
const DECKY_MODAL_DEFAULTS = { strTitle: "Decky Dialog", bHideMainWindowForPopouts: false };

const openModals = new Set<symbol>();

// Steam drops gamepad focus to the QAM tab strip when a modal closes; hand it back
// to the panel control that opened it. A modal opened from another one has no panel
// control to return to, even if a stale one under the first modal still looks focused.
type ModalArgs = Parameters<typeof showDeckyModal>;
export const showModal = (modal: ModalArgs[0], parent?: ModalArgs[1], props?: ModalArgs[2], dialog?: string) => {
  const doc = openModals.size === 0 ? getQamDocument() : null;
  const opener = doc?.querySelector<HTMLElement>(".pdc-root .gpfocus") ?? null;
  const label = opener ? controlLabel(opener) : "";
  const token = Symbol();
  openModals.add(token);
  let closed = false;
  const onClose = () => {
    if (closed) return;
    closed = true;
    openModals.delete(token);
    props?.fnOnClose?.();
    if (doc && opener) returnFocus(doc, opener, label);
  };
  try {
    const result = showDeckyModal(modal, parent, { ...DECKY_MODAL_DEFAULTS, ...props, fnOnClose: onClose });
    if (dialog && !closed) trackProductEvent("dialog_opened", dialog);
    return {
      ...result,
      Close: () => {
        result.Close();
        onClose();
      },
    };
  } catch (error) {
    closed = true;
    openModals.delete(token);
    throw error;
  }
};

// Context menus close the QAM the same way: the caller runs the returned function once
// the menu is done, picked or cancelled.
export function rememberOpener(): () => void {
  const doc = getQamDocument();
  const opener = doc?.querySelector<HTMLElement>(".pdc-root .gpfocus") ?? null;
  const label = opener ? controlLabel(opener) : "";
  let done = false;
  return () => {
    if (done || !doc || !opener) return;
    done = true;
    returnFocus(doc, opener, label);
  };
}
