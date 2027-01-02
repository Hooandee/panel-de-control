const TRANSPARENT = /^(transparent|rgba\(0, 0, 0, 0\))$/;

/** The colour painted behind an element, for one that covers what scrolls under it. */
export function backgroundBehind(element: HTMLElement): string | null {
  const view = element.ownerDocument.defaultView;
  for (let parent = element.parentElement; view && parent; parent = parent.parentElement) {
    const { backgroundColor } = view.getComputedStyle(parent);
    if (!TRANSPARENT.test(backgroundColor)) return backgroundColor;
  }
  return null;
}

/**
 * Decky's title bar stays over the page while it scrolls but has no background, so the page shows through it.
 * While it is sticky, gives the bar (the title's nearest ancestor with Decky's title class) the background the quick access menu paints
 * behind it, whatever the theme, and returns how to undo it.
 */
export function solidTitleBar(title: HTMLElement | null, titleClass: string | undefined): () => void {
  const bar = titleClass ? title?.parentElement?.closest<HTMLElement>(`.${CSS.escape(titleClass.split(" ")[0])}`) : null;
  const view = bar?.ownerDocument.defaultView;
  // A theme may let the bar scroll with the page; then nothing passes under it and it keeps the theme's look.
  if (!bar || !view || view.getComputedStyle(bar).position !== "sticky") return () => undefined;
  const background = backgroundBehind(bar);
  if (!background) return () => undefined;
  // Themes clear the bar's background with !important.
  bar.style.setProperty("background-color", background, "important");
  return () => bar.style.removeProperty("background-color");
}

/**
 * Keeps the bar painted while it is mounted: a theme's rules arrive in several stylesheets, so the bar is checked
 * again after any of them changes, not only when a token does.
 */
export function keepTitleBarSolid(title: HTMLElement | null, titleClass: string | undefined): () => void {
  let undo = solidTitleBar(title, titleClass);
  const doc = title?.ownerDocument;
  const view = doc?.defaultView;
  if (!doc?.head || !view) return () => undo();
  let frame = 0;
  const repaint = () => {
    frame = 0;
    undo();
    undo = solidTitleBar(title, titleClass);
  };
  const styles = new view.MutationObserver(() => {
    if (!frame) frame = view.requestAnimationFrame(repaint);
  });
  styles.observe(doc.head, { childList: true, subtree: true, characterData: true });
  return () => {
    styles.disconnect();
    if (frame) view.cancelAnimationFrame(frame);
    undo();
  };
}
