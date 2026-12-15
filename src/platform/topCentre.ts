/** How far down from the top of the screen the custom HUD reaches at the top centre, in CSS pixels of Steam's main
 *  window: Panel's own in-game notices sit below it instead of on top of it. Zero when nothing is there. */
let reach = 0;
const listeners = new Set<() => void>();

export const topCentreReach = (): number => reach;

export function setTopCentreReach(next: number): void {
  const rounded = Math.max(0, Math.round(next));
  if (rounded === reach) return;
  reach = rounded;
  listeners.forEach((wake) => wake());
}

export function onTopCentreReach(wake: () => void): () => void {
  listeners.add(wake);
  return () => { listeners.delete(wake); };
}
