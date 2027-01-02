import { Navigation } from "@decky/ui";

import { type ConnectLink, ConnectRefusal, type LinkEnd, themeChannels } from "./themeChannels";

/** A console that wakes up after the time ran out needs a moment to get its network back. */
const WAKE_UP_MS = 60_000;

/** A pause that asks to wait is not the end of the link: the next question just comes later. */
const isPause = (error: unknown): error is ConnectRefusal => error instanceof ConnectRefusal
  && (error.code === "offline" || error.code === "unavailable" || error.code === "too_many_requests");

export interface LinkWait {
  /** Null once linked, or the code of the refusal. Never settles when it is stopped, unless the phone was faster. */
  readonly ended: Promise<string | null>;
  readonly over: () => boolean;
  stop(end: LinkEnd): void;
}

/** Asks about this code until somebody answers on the phone, it runs out or it is stopped. */
export function waitForLink(link: ConnectLink, endsAt: number): LinkWait {
  let over = false;
  let giveUpAt: number | null = null;
  let timer: ReturnType<typeof setTimeout>;
  let settle: (refusal: string | null) => void;
  const ended = new Promise<string | null>((resolve) => { settle = resolve; });
  const stop = (end: LinkEnd) => {
    if (over) return;
    over = true;
    clearTimeout(timer);
    void themeChannels.cancelLink(end, link.userCode);
  };
  const refuse = (code: string) => {
    if (over) return;
    stop(code === "expired" ? "expired" : "failed");
    settle(code);
  };
  const ask = async () => {
    // Once more when time runs out: it may have been approved while the console slept.
    const last = Date.now() >= endsAt;
    let wait = link.interval;
    try {
      if (await themeChannels.checkLink(link.userCode)) {
        over = true;
        return settle(null);
      }
      if (last) return refuse("expired");
    } catch (error) {
      if (!isPause(error)) return refuse(error instanceof ConnectRefusal ? error.code : "unavailable");
      if (last) giveUpAt ??= Date.now() + WAKE_UP_MS;
      if (giveUpAt !== null && Date.now() >= giveUpAt) return refuse("expired");
      wait = Math.max(wait, error.retryAfter ?? 0);
    }
    // Never past the end, so the last question comes on time.
    if (!over) timer = setTimeout(() => void ask(), Math.min(wait * 1000, Math.max(0, (giveUpAt ?? endsAt) - Date.now())));
  };
  timer = setTimeout(() => void ask(), link.interval * 1000);
  return { ended, over: () => over, stop };
}

let inBrowser: LinkWait | null = null;

/** Only one code waits at a time: a new one, or the plugin going away, ends the one still open in the browser. */
export function stopBrowserLink(): void {
  inBrowser?.stop("cancelled");
  inBrowser = null;
}

/** Signs in with Steam's own browser instead of a phone. The windows over it are closed by now, so the wait goes on here.
 * `back` gets the code of the refusal, if it was one. Running out of time opens nothing: it may be over a game by then. */
export function linkInBrowser(wait: LinkWait, url: string, back: (refusal?: string) => void): void {
  stopBrowserLink();
  inBrowser = wait;
  void wait.ended.then((refusal) => {
    if (inBrowser !== wait) return;
    inBrowser = null;
    if (refusal === null) back();
    else if (refusal !== "expired") back(refusal);
  });
  if (!wait.over()) Navigation.NavigateToExternalWeb(url);
}
