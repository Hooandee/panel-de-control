import { RefObject, useLayoutEffect, useState } from "react";

/**
 * The element's content size, following it live. The editors live in Steam's main window, so its own ResizeObserver is
 * the one to use. With `deferred`, the first size waits for the observer's report after layout instead of forcing a
 * layout now: for long lists of elements that can show a frame without it.
 */
export function useElementSize(ref: RefObject<HTMLElement | null>, deferred = false): { width: number; height: number } {
  const [size, setSize] = useState({ width: 0, height: 0 });
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return undefined;
    const measure = () => setSize((previous) => (previous.width === element.clientWidth && previous.height === element.clientHeight ? previous : { width: element.clientWidth, height: element.clientHeight }));
    const Observer = (element.ownerDocument.defaultView as (Window & { ResizeObserver?: typeof ResizeObserver }) | null)?.ResizeObserver;
    if (!deferred || !Observer) measure();
    if (!Observer) return undefined;
    const observer = new Observer(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [ref, deferred]);
  return size;
}
