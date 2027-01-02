import { DialogButton, Focusable, ModalRoot } from "@decky/ui";
import { type CSSProperties, type ReactNode, useEffect, useRef, useState } from "react";
import { LuLock } from "react-icons/lu";

import { useI18n } from "../i18n";
import { showModal } from "../navigation/showModal";
import { theme, themed } from "../theme";
import { isPause, linkInBrowser, refusalEnd, stopBrowserLink, waitUntil } from "../themes/browserLink";
import { type ConnectLink, ConnectRefusal, type LinkEnd, themeChannels } from "../themes/themeChannels";
import { FocusRoot } from "./FocusRoot";
import { QrCode } from "./QrCode";

const QR_SIZE = 264;
const WINDOW_CLOSES_MS = 300;
const KNOWN_REFUSALS = new Set(["denied", "expired", "offline", "daily_limit", "unverified"]);

export function connectRefusalKey(code: string): string {
  return `themes.connect.${KNOWN_REFUSALS.has(code) ? code : "unavailable"}`;
}

type View = { kind: "starting" } | { kind: "code"; link: ConnectLink; endsAt: number } | { kind: "no_access" } | { kind: "refused"; code: string };

/** Only these need a new code; any other failure while checking the tier keeps the link. */
const NEEDS_LINK = new Set(["relink", "unlinked"]);

const STEP_NUMBER_STYLE: CSSProperties = themed(() => ({
  width: 26,
  height: 26,
  flexShrink: 0,
  display: "grid",
  placeItems: "center",
  borderRadius: theme.shape.round,
  fontWeight: 700,
  color: theme.color.accent,
  background: `rgba(${theme.color.accentRgb},0.16)`,
}));

const TITLE_STYLE: CSSProperties = { margin: 0, fontSize: 28, lineHeight: 1.1, letterSpacing: -0.5 };

function Step({ number, children }: { number: number; children: ReactNode }) {
  return (
    <li style={{ display: "flex", alignItems: "center", gap: theme.space.md }}>
      <span aria-hidden style={STEP_NUMBER_STYLE}>{number}</span>
      <div style={{ minWidth: 0 }}>{children}</div>
    </li>
  );
}

interface ConnectModalProps {
  themeId: string;
  /** False when the device is linked already and only its Patreon tier has to be explained. */
  link: boolean;
  onStable: boolean;
  onGranted: () => void;
  /** The device has a session now, or Connect has answered about it: what the screen knows is out of date. */
  onLinked: () => void;
  /** Steam's browser opens under every window: `leave` closes the one below this, `back` opens it again to go on from
   * there once linked, or to say what went wrong. */
  browser: { leave: () => void; back: (refusal?: string) => void };
  closeModal?: () => void;
}

export function ConnectModal({ themeId, link, onStable, onGranted, onLinked, browser, closeModal }: ConnectModalProps) {
  const { t } = useI18n();
  const [view, setView] = useState<View>(link ? { kind: "starting" } : { kind: "no_access" });
  const [attempt, setAttempt] = useState(0);
  const [now, setNow] = useState(Date.now);
  const [checking, setChecking] = useState(false);
  const [linked, setLinked] = useState(!link);
  const mounted = useRef(true);
  const leaving = useRef<LinkEnd>("gone");
  const leave = (how: LinkEnd) => () => {
    leaving.current = how;
    closeModal?.();
  };
  const handedOver = useRef(false);
  const useBrowser = (current: ConnectLink, endsAt: number) => {
    handedOver.current = true;
    closeModal?.();
    // Steam only closes the window that is on top, so the one below waits its turn.
    setTimeout(() => {
      browser.leave();
      linkInBrowser(current, endsAt, browser.back);
    }, WINDOW_CLOSES_MS);
  };
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  const checkAccess = async () => {
    setChecking(true);
    let next: View | null;
    try {
      const access = await themeChannels.access(themeId);
      onLinked();
      next = access === "granted" ? null
        : access === "none" ? { kind: "no_access" }
          : { kind: "refused", code: access };
    } catch (error) {
      next = { kind: "refused", code: error instanceof ConnectRefusal ? error.code : "unavailable" };
    }
    if (!mounted.current) return;
    if (next?.kind === "refused" && NEEDS_LINK.has(next.code)) {
      setLinked(false);
      next = { kind: "refused", code: "expired" };
    }
    setChecking(false);
    if (next) setView(next);
    else {
      closeModal?.();
      onGranted();
    }
  };

  useEffect(() => {
    if (!link && attempt === 0) return undefined;
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const ask = async (current: ConnectLink, endsAt: number) => {
      // Once more when time runs out: it may have been approved while the console slept.
      const last = Date.now() >= endsAt;
      let wait = current.interval;
      try {
        if (await themeChannels.checkLink()) {
          onLinked();
          if (!live) return;
          setLinked(true);
          await checkAccess();
          return;
        }
      } catch (error) {
        if (!isPause(error)) {
          void themeChannels.cancelLink(refusalEnd(error));
          if (live) setView({ kind: "refused", code: error instanceof ConnectRefusal ? error.code : "unavailable" });
          return;
        }
        wait = Math.max(wait, error.retryAfter ?? 0);
      }
      if (!live) return;
      if (last) {
        void themeChannels.cancelLink("expired");
        setView({ kind: "refused", code: "expired" });
      } else timer = setTimeout(() => void ask(current, endsAt), waitUntil(endsAt, wait));
    };
    setView({ kind: "starting" });
    stopBrowserLink();
    themeChannels.startLink().then((current) => {
      if (!live) return void themeChannels.cancelLink(leaving.current);
      setNow(Date.now());
      const endsAt = Date.now() + current.expiresIn * 1000;
      setView({ kind: "code", link: current, endsAt });
      timer = setTimeout(() => void ask(current, endsAt), current.interval * 1000);
    }, (error) => {
      if (live) setView({ kind: "refused", code: error instanceof ConnectRefusal ? error.code : "unavailable" });
    });
    return () => {
      live = false;
      clearTimeout(timer);
      if (!handedOver.current) void themeChannels.cancelLink(leaving.current);
    };
  }, [attempt]);

  const showing = view.kind === "code" ? view.endsAt : null;
  useEffect(() => {
    if (showing === null) return undefined;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [showing]);

  const seconds = showing === null ? 0 : Math.max(0, Math.ceil((showing - now) / 1000));
  const muted = { color: theme.color.textMuted, lineHeight: 1.45 };
  return (
    <ModalRoot bAllowFullSize onCancel={leave("closed")} onEscKeypress={leave("closed")}>
      <FocusRoot>
        {view.kind === "code" ? (
          <div data-pdc-connect="code" style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 44, minHeight: QR_SIZE, boxSizing: "border-box", width: "fit-content", margin: "0 auto", ...theme.card, padding: theme.space.lg, color: theme.color.textPrimary }}>
            <div style={{ flexShrink: 0, textAlign: "center" }}>
              <QrCode text={view.link.url} size={QR_SIZE} />
              <div style={{ ...muted, marginTop: theme.space.sm }}>{new URL(view.link.url).host}</div>
            </div>
            <div style={{ minWidth: 0, maxWidth: 400 }}>
              <h2 style={TITLE_STYLE}>{t("themes.connect.title")}</h2>
              <ol style={{ listStyle: "none", margin: `${theme.space.lg}px 0`, padding: 0, display: "grid", gap: theme.space.md }}>
                <Step number={1}>{t("themes.connect.step.scan")}</Step>
                <Step number={2}>
                  {t("themes.connect.step.code")}
                  <div style={{ marginTop: theme.space.xs, fontSize: 26, lineHeight: 1.1, fontWeight: 700, letterSpacing: 2 }}>{view.link.userCode}</div>
                </Step>
                <Step number={3}>{t("themes.connect.step.login")}</Step>
              </ol>
              <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
                <DialogButton onClick={leave("cancelled")}>{t("themes.install.confirm.cancel")}</DialogButton>
                <DialogButton onClick={() => useBrowser(view.link, view.endsAt)}>{t("themes.connect.browser")}</DialogButton>
              </Focusable>
              <div style={{ ...muted, marginTop: theme.space.sm, fontVariantNumeric: "tabular-nums" }}>
                {t("themes.connect.waiting", { time: `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}` })}
              </div>
            </div>
          </div>
        ) : (
          <div data-pdc-connect={view.kind} style={{ maxWidth: 420, margin: "0 auto", ...theme.card, padding: theme.space.lg, display: "flex", flexDirection: "column", gap: theme.space.md, color: theme.color.textPrimary }}>
            {view.kind === "no_access" ? <LuLock size={28} aria-hidden color={theme.color.accent} /> : null}
            <h2 style={TITLE_STYLE}>{t(view.kind === "no_access" ? "themes.connect.noAccess.title" : "themes.connect.title")}</h2>
            <div role="status" style={muted}>
              {t(view.kind === "starting" ? "themes.connect.starting" : view.kind === "no_access" ? "themes.connect.noAccess.desc" : connectRefusalKey(view.code))}
            </div>
            <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
              {view.kind === "refused" ? (
                <DialogButton onClick={() => (linked ? void checkAccess() : setAttempt((count) => count + 1))} disabled={checking}>
                  {t(linked ? "themes.connect.retry" : "themes.connect.again")}
                </DialogButton>
              ) : null}
              <DialogButton onClick={leave("cancelled")}>
                {t(view.kind === "starting" ? "themes.install.confirm.cancel" : view.kind === "no_access" && onStable ? "themes.connect.stay" : "themes.connect.close")}
              </DialogButton>
              {view.kind === "no_access" ? (
                <DialogButton onClick={() => void checkAccess()} disabled={checking}>{t("themes.connect.retry")}</DialogButton>
              ) : null}
            </Focusable>
          </div>
        )}
      </FocusRoot>
    </ModalRoot>
  );
}

/** Runs `granted` once this device may download the theme's early builds, asking for whatever is missing. `linked` runs
 * whenever the session changed. */
export async function withEarlyAccess(theme: { id: string; linked: boolean; onStable: boolean }, granted: () => void, linked: () => void, browser: ConnectModalProps["browser"]): Promise<void> {
  const open = (link: boolean) => {
    showModal(<ConnectModal themeId={theme.id} link={link} onStable={theme.onStable} onGranted={granted} onLinked={linked} browser={browser} />);
  };
  if (!theme.linked) return open(true);
  try {
    const access = await themeChannels.access(theme.id);
    if (access === "granted") return granted();
    if (access === "unverified") throw new ConnectRefusal("unverified");
    return open(access === "relink");
  } catch (error) {
    if (error instanceof ConnectRefusal && error.code === "unlinked") {
      linked();
      return open(true);
    }
    throw error;
  }
}
