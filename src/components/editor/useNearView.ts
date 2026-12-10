import { RefObject, useLayoutEffect, useState } from "react";

/**
 * Turns true once the element comes within `margin` px of its window's viewport, and stays true. Lists of heavy
 * previews mount only what is about to be seen. Without an IntersectionObserver it is true at once.
 */
export function useNearView(ref: RefObject<HTMLElement | null>, margin = 240): boolean {
  const [near, setNear] = useState(false);
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element || near) return undefined;
    const Observer = (element.ownerDocument.defaultView as (Window & { IntersectionObserver?: typeof IntersectionObserver }) | null)?.IntersectionObserver;
    if (!Observer) { setNear(true); return undefined; }
    const observer = new Observer((entries) => { if (entries.some((entry) => entry.isIntersecting)) setNear(true); }, { rootMargin: `${margin}px 0px` });
    observer.observe(element);
    return () => observer.disconnect();
  }, [ref, margin, near]);
  return near;
}
