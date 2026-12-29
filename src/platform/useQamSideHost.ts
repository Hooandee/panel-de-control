import { findSP } from "@decky/ui";
import { useEffect, useState } from "react";

import { qamPanelWidth, subscribeQamSurface, type QamSurface } from "./qamSurface";
import { subscribeVirtualKeyboard } from "./virtualKeyboard";

const GAP_PX = 14;
const SETTLE_MS = 320;

function mainDocument(): Document | null {
  try {
    return findSP()?.document ?? null;
  } catch {
    return null;
  }
}

/**
 * A place beside the QAM. The QAM window starts at the panel's edge, so what goes next to it lives in
 * Steam's main window, which Steam also shows over a running game while the QAM is open. `right` is
 * measured from the QAM's layout, and is null while the QAM is closed, there is no room, or Steam's
 * on-screen keyboard is up (it would cover the keys of a chat).
 */
export function useQamSideHost(id: string, width: number): { host: HTMLDivElement | null; right: number | null } {
  const [surface, setSurface] = useState<QamSurface | null>(null);
  const [host, setHost] = useState<HTMLDivElement | null>(null);
  const [right, setRight] = useState<number | null>(null);
  const [keyboardShown, setKeyboardShown] = useState(false);

  useEffect(() => subscribeQamSurface(setSurface), []);
  useEffect(() => subscribeVirtualKeyboard(setKeyboardShown), []);

  useEffect(() => {
    const doc = mainDocument();
    if (!doc?.body) return;
    doc.getElementById(id)?.remove();
    const node = doc.createElement("div");
    node.id = id;
    doc.body.appendChild(node);
    setHost(node);
    return () => {
      node.remove();
      setHost(null);
    };
  }, [id]);

  useEffect(() => {
    if (!surface?.visible) {
      setRight(null);
      return;
    }
    const mainView = host?.ownerDocument.defaultView;
    if (!mainView) return;
    const measure = () => {
      const panel = qamPanelWidth(surface.document);
      setRight(panel !== null && panel + GAP_PX + width < mainView.innerWidth ? panel + GAP_PX : null);
    };
    measure();
    const settle = mainView.setTimeout(measure, SETTLE_MS);
    return () => mainView.clearTimeout(settle);
  }, [surface?.visible, surface?.document, host, width]);

  return { host, right: keyboardShown ? null : right };
}
