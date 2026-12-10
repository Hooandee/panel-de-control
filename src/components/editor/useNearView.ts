import { RefObject, useLayoutEffect, useState } from "react";

// Siblings share their list: reading the computed style of every ancestor for each one costs a style pass apiece.
const scrollers = new WeakMap<Element, HTMLElement | null>();
function scrollerOf(element: HTMLElement): HTMLElement | null {
  const parent = element.parentElement;
  if (!parent) return null;
  if (scrollers.has(parent)) return scrollers.get(parent)!;
  const view = element.ownerDocument.defaultView;
  const found = view && /(auto|scroll)/.test(view.getComputedStyle(parent).overflowY) ? parent : scrollerOf(parent);
  scrollers.set(parent, found);
  return found;
}

// Heavy previews coming into view take turns, one per frame, so a list scrolled into many at once keeps moving.
const waiting: Array<() => void> = [];
// The window whose frames move the queue; a caller in another window (Steam rebuilt the menu's) takes it over.
let pumping: Window | null = null;
function takeTurn(view: Window, start: () => void): () => void {
  waiting.push(start);
  if (pumping !== view) {
    pumping = view;
    const pump = () => {
      if (pumping !== view) return;
      waiting.shift()?.();
      if (waiting.length) view.requestAnimationFrame(pump);
      else pumping = null;
    };
    view.requestAnimationFrame(pump);
  }
  return () => {
    const index = waiting.indexOf(start);
    if (index >= 0) waiting.splice(index, 1);
  };
}

/**
 * Turns true once the element comes within `margin` px of the list it scrolls in (and its turn comes), and stays
 * true. Lists of heavy previews mount only what is about to be seen. Without an IntersectionObserver it is true at once.
 */
export function useNearView(ref: RefObject<HTMLElement | null>, margin = 240): boolean {
  const [near, setNear] = useState(false);
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element || near) return undefined;
    const view = element.ownerDocument.defaultView as (Window & { IntersectionObserver?: typeof IntersectionObserver }) | null;
    const Observer = view?.IntersectionObserver;
    if (!view || !Observer) { setNear(true); return undefined; }
    let leave: (() => void) | null = null;
    // Measured against the list that scrolls: against the window its clipping cancels the margin.
    const observer = new Observer((entries) => {
      if (leave || !entries.some((entry) => entry.isIntersecting)) return;
      observer.disconnect();
      leave = takeTurn(view, () => setNear(true));
    }, { root: scrollerOf(element), rootMargin: `${margin}px 0px` });
    observer.observe(element);
    return () => { observer.disconnect(); leave?.(); };
  }, [ref, margin, near]);
  return near;
}
