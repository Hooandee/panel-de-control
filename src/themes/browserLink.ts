import { Navigation } from "@decky/ui";

import { type ConnectLink, ConnectRefusal, type LinkEnd, themeChannels } from "./themeChannels";

/** A pause that asks to wait is not the end of the link: the next question just comes later. */
export const isPause = (error: unknown): error is ConnectRefusal => error instanceof ConnectRefusal
  && (error.code === "offline" || error.code === "unavailable" || error.code === "too_many_requests");

/** What to tell Connect when asking is over for good. */
export const refusalEnd = (error: unknown): LinkEnd => error instanceof ConnectRefusal && error.code === "expired" ? "expired" : "failed";

/** Never past the end, so the last question comes on time. */
export const waitUntil = (endsAt: number, seconds: number): number => Math.min(seconds * 1000, Math.max(0, endsAt - Date.now()));

let stopWaiting: (() => void) | null = null;

/** Only one code waits at a time: a new one, or the plugin going away, ends the one still open in the browser. */
export function stopBrowserLink(): void {
  stopWaiting?.();
}

/** Signs in with Steam's own browser instead of a phone. The windows over it are closed by now, so the wait lives here.
 * `back` gets the code of the refusal, if it was one. Running out of time opens nothing: it may be over a game by then. */
export function linkInBrowser(link: ConnectLink, endsAt: number, back: (refusal?: string) => void): void {
  stopBrowserLink();
  let timer: ReturnType<typeof setTimeout>;
  const finish = (end?: LinkEnd) => {
    clearTimeout(timer);
    stopWaiting = null;
    if (end) void themeChannels.cancelLink(end);
  };
  const stop = () => finish("cancelled");
  const ask = async () => {
    // Once more when time runs out: it may have been approved while the console slept.
    const last = Date.now() >= endsAt;
    let wait = link.interval;
    try {
      const done = await themeChannels.checkLink();
      if (stopWaiting !== stop) return;
      if (done) {
        finish();
        return back();
      }
    } catch (error) {
      if (stopWaiting !== stop) return;
      if (!isPause(error)) {
        finish(refusalEnd(error));
        if (refusalEnd(error) !== "expired") back(error instanceof ConnectRefusal ? error.code : "unavailable");
        return;
      }
      wait = Math.max(wait, error.retryAfter ?? 0);
    }
    if (last) return finish("expired");
    timer = setTimeout(() => void ask(), waitUntil(endsAt, wait));
  };
  stopWaiting = stop;
  timer = setTimeout(() => void ask(), link.interval * 1000);
  Navigation.NavigateToExternalWeb(link.url);
}
