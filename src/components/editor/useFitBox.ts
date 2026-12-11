import { RefObject, useLayoutEffect, useState } from "react";

/** Largest `aspect` (width over height) box that fits the element, following its size live. `inset` is kept free all round for outlines. */
export function useFitBox(area: RefObject<HTMLElement | null>, aspect: number, inset = 3): { width: number; height: number } {
  // Until the element has a size (first paint, or no layout at all) the stage uses a stand-in size.
  const [box, setBox] = useState({ width: Math.round(aspect * 200), height: 200 });
  useLayoutEffect(() => {
    const element = area.current;
    if (!element) return undefined;
    const measure = () => {
      const w = element.clientWidth - inset * 2;
      const h = element.clientHeight - inset * 2;
      if (w <= 0 || h <= 0) return;
      const width = Math.floor(Math.min(w, h * aspect));
      const height = Math.floor(width / aspect);
      setBox((previous) => (previous.width === width && previous.height === height ? previous : { width, height }));
    };
    measure();
    const Observer = (element.ownerDocument.defaultView as (Window & { ResizeObserver?: typeof ResizeObserver }) | null)?.ResizeObserver;
    if (!Observer) return undefined;
    const observer = new Observer(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [area, aspect, inset]);
  return box;
}
