import { RefObject, useLayoutEffect, useState } from "react";

export interface FitSpec {
  /** Natural size of the stage in whole units (LEDs, grid cells): the stage keeps this aspect. */
  width: number;
  height: number;
  min?: number;
  max?: number;
  /** Value used until the first measurement. */
  initial?: number;
}

/** Largest whole scale (pixels per unit) whose `width`×`height` stage fits the element, following its size live. */
export function useFitPitch(area: RefObject<HTMLElement | null>, { width, height, min = 3, max = 14, initial = 5 }: FitSpec): number {
  const [pitch, setPitch] = useState(initial);
  useLayoutEffect(() => {
    const element = area.current;
    if (!element) return undefined;
    const measure = () => {
      const { clientWidth: w, clientHeight: h } = element;
      if (!w || !h) return;
      setPitch(Math.max(min, Math.min(max, Math.floor(Math.min(w / width, h / height)))));
    };
    measure();
    // The editor lives in Steam's main window, so its ResizeObserver is the one to use.
    const Observer = (element.ownerDocument.defaultView as (Window & { ResizeObserver?: typeof ResizeObserver }) | null)?.ResizeObserver;
    if (!Observer) return undefined;
    const observer = new Observer(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [area, width, height, min, max]);
  return pitch;
}
