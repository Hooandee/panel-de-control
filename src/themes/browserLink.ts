import { Navigation } from "@decky/ui";

import { type ConnectLink, ConnectRefusal, type LinkEnd, themeChannels } from "./themeChannels";

/** A pause that asks to wait is not the end of the link: the next question just comes later. */
export const isPause = (error: unknown): error is ConnectRefusal => error instanceof ConnectRefusal
  && (error.code === "offline" || error.code === "unavailable" || error.code === "too_many_requests");

/** What to tell Connect when asking is over for good. */
export const refusalEnd = (error: unknown): LinkEnd => error instanceof ConnectRefusal && error.code === "expired" ? "expired" : "failed";

let stopWaiting: (() => void) | null = null;

/** Only one code waits at a time: a new one, or the plugin going away, ends the one still open in the browser. */
export function stopBrowserLink(): void {
  stopWaiting?.();
}

/** Signs in with Steam's own browser instead of a phone. The windows over it are closed by now, so the wait lives here. */
export function linkInBrowser(link: ConnectLink, endsAt: number, linked: () => void): void {
  stopBrowserLink();
  let timer: ReturnType<typeof setTimeout>;
  const finish = (end?: LinkEnd) => {
    clearTimeout(timer);
    stopWaiting = null;
    if (end) void themeChannels.cancelLink(end);
  };
  const stop = () => finish("cancelled");
  const ask = async () => {
    if (Date.now() >= endsAt) return finish("expired");
    let wait = link.interval;
    try {
      const done = await themeChannels.checkLink();
      if (stopWaiting !== stop) return;
      if (done) {
        finish();
        return linked();
      }
    } catch (error) {
      if (stopWaiting !== stop) return;
      if (!isPause(error)) return finish(refusalEnd(error));
      wait = Math.max(wait, error.retryAfter ?? 0);
    }
    timer = setTimeout(() => void ask(), wait * 1000);
  };
  stopWaiting = stop;
  timer = setTimeout(() => void ask(), link.interval * 1000);
  Navigation.NavigateToExternalWeb(link.url);
}
