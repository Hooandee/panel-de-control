const TRANSPARENT = /^(transparent|rgba\(0, 0, 0, 0\))$/;

/**
 * Decky's title bar stays over the page while it scrolls but has no background, so the page shows through it.
 * Gives the bar (the title's nearest ancestor with Decky's title class) the background the quick access menu paints
 * behind it, whatever the theme, and returns how to undo it.
 */
export function solidTitleBar(title: HTMLElement | null, titleClass: string | undefined): () => void {
  const bar = titleClass ? title?.parentElement?.closest<HTMLElement>(`.${CSS.escape(titleClass.split(" ")[0])}`) : null;
  const view = bar?.ownerDocument.defaultView;
  if (!bar || !view) return () => undefined;
  let painted = bar.parentElement;
  while (painted && TRANSPARENT.test(view.getComputedStyle(painted).backgroundColor)) painted = painted.parentElement;
  if (!painted) return () => undefined;
  // Themes clear the bar's background with !important.
  bar.style.setProperty("background-color", view.getComputedStyle(painted).backgroundColor, "important");
  return () => bar.style.removeProperty("background-color");
}
