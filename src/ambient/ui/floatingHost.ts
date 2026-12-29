/** Steam may replace the portal or the whole body without unmounting Decky's component. */
export function watchFloatingHost(host: HTMLElement, view: Window, release: () => void): () => void {
  const doc = host.ownerDocument;
  const observer = new MutationObserver(repair);
  let body: HTMLElement | null = null;
  function repair() {
    if (doc.body !== body) {
      observer.disconnect();
      body = doc.body;
      observer.observe(doc.documentElement, { childList: true });
      if (body) observer.observe(body, { childList: true });
    }
    if (host.isConnected) return;
    release();
    // A newer instance may already own the player.
    if (body && !doc.getElementById(host.id)) body.appendChild(host);
  }
  repair();
  view.addEventListener("pagehide", release);
  return () => {
    observer.disconnect();
    view.removeEventListener("pagehide", release);
  };
}
