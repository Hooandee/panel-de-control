import { findSP } from "@decky/ui";

const FALLBACK = 16 / 10;

/** Width over height of Steam's main window, the screen the HUD is drawn over; 16:10 when it cannot be read. */
export function screenAspect(): number {
  try {
    const win = findSP();
    const ratio = win && win.innerWidth > 0 && win.innerHeight > 0 ? win.innerWidth / win.innerHeight : FALLBACK;
    return Math.min(2.4, Math.max(1.2, ratio));
  } catch {
    return FALLBACK;
  }
}
