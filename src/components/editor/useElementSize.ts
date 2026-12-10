import { RefObject, useLayoutEffect, useState } from "react";

/** The element's content size, following it live. The editors live in Steam's main window, so its own ResizeObserver is the one to use. */
export function useElementSize(ref: RefObject<HTMLElement | null>): { width: number; height: number } {
  const [size, setSize] = useState({ width: 0, height: 0 });
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return undefined;
    const measure = () => setSize((previous) => (previous.width === element.clientWidth && previous.height === element.clientHeight ? previous : { width: element.clientWidth, height: element.clientHeight }));
    const Observer = (element.ownerDocument.defaultView as (Window & { ResizeObserver?: typeof ResizeObserver }) | null)?.ResizeObserver;
    // The observer's first report comes after layout, where reading the size is free; measuring here forces a layout per element.
    if (!Observer) { measure(); return undefined; }
    const observer = new Observer(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [ref]);
  return size;
}
