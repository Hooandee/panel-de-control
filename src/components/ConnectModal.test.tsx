// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { configureThemeChannelsHost, type ThemeChannelsHost } from "../themes/themeChannels";

const mocks = vi.hoisted(() => ({ showModal: vi.fn(), openWeb: vi.fn() }));
vi.mock("@decky/ui", () => ({
  Navigation: { NavigateToExternalWeb: mocks.openWeb },
  ModalRoot: ({ children }: { children?: ReactNode }) => <div>{children}</div>,
  Focusable: ({ children }: { children?: ReactNode }) => <div>{children}</div>,
  DialogButton: ({ children, onClick, disabled }: { children?: ReactNode; onClick?: () => void; disabled?: boolean }) => (
    <button onClick={onClick} disabled={disabled}>{children}</button>
  ),
}));
vi.mock("../navigation/showModal", () => ({ showModal: mocks.showModal }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string, values?: { time?: string }) => `${key}${values?.time ? ` ${values.time}` : ""}` }) }));
vi.mock("./FocusRoot", () => ({ FocusRoot: ({ children }: { children?: ReactNode }) => <div>{children}</div> }));

import { ConnectModal, withEarlyAccess } from "./ConnectModal";

const BROWSER = { leave: () => {}, back: () => {} };
const LINK = { ok: true, userCode: "BCDF-GHJK", url: "https://connect.test/link?code=BCDFGHJK", expiresIn: 600, interval: 3 };
let host: { [Key in keyof ThemeChannelsHost]: ReturnType<typeof vi.fn> };
let release: () => void;
const tick = (seconds: number) => act(() => vi.advanceTimersByTimeAsync(seconds * 1000));

function open(link = true) {
  const events = { onGranted: vi.fn(), onLinked: vi.fn(), closeModal: vi.fn(), browser: { leave: vi.fn(), back: vi.fn() } };
  render(<ConnectModal themeId="a-theme" link={link} onStable {...events} />);
  return events;
}

beforeEach(() => {
  vi.useFakeTimers();
  host = {
    check: vi.fn(), review: vi.fn(), choose: vi.fn(), unlink: vi.fn(),
    access: vi.fn(async () => ({ ok: true, access: "granted" })),
    startLink: vi.fn(async () => LINK),
    checkLink: vi.fn(async () => ({ ok: true, linked: false })),
    cancelLink: vi.fn(async () => ({ ok: true })),
  };
  release = configureThemeChannelsHost(host as unknown as ThemeChannelsHost);
});
afterEach(() => { cleanup(); release(); vi.useRealTimers(); vi.clearAllMocks(); });

describe("ConnectModal", () => {
  it("shows the code, waits for the phone and continues once access is granted", async () => {
    const events = open();
    await tick(0);
    expect(screen.getByRole("img", { name: LINK.url })).toBeTruthy();
    expect(screen.getByText("connect.test")).toBeTruthy();
    expect(screen.getByText("BCDF-GHJK")).toBeTruthy();
    expect(screen.getByText("themes.connect.waiting 10:00")).toBeTruthy();
    await tick(3);
    expect(host.checkLink).toHaveBeenCalledTimes(1);
    host.checkLink.mockResolvedValue({ ok: true, linked: true });
    await tick(3);
    expect(events.onLinked).toHaveBeenCalled();
    expect(events.closeModal).toHaveBeenCalledOnce();
    expect(events.onGranted).toHaveBeenCalledOnce();
  });

  it("keeps waiting when it is asked to slow down", async () => {
    host.checkLink.mockResolvedValue({ ok: false, code: "too_many_requests", retryAfter: 30 });
    open();
    await tick(3);
    await tick(29);
    expect(host.checkLink).toHaveBeenCalledTimes(1);
    await tick(1);
    expect(host.checkLink).toHaveBeenCalledTimes(2);
    expect(screen.getByText("BCDF-GHJK")).toBeTruthy();
  });

  it("says why it stopped and offers another code", async () => {
    host.checkLink.mockResolvedValue({ ok: false, code: "denied", retryAfter: null });
    open();
    await tick(3);
    expect(screen.getByRole("status").textContent).toBe("themes.connect.denied");
    fireEvent.click(screen.getByText("themes.connect.again"));
    await tick(0);
    expect(host.startLink).toHaveBeenCalledTimes(2);
    expect(screen.getByText("BCDF-GHJK")).toBeTruthy();
  });

  it("explains a tier without early and can check it again", async () => {
    host.access.mockResolvedValueOnce({ ok: true, access: "none" });
    const events = open(false);
    expect(host.startLink).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("themes.connect.retry"));
    await tick(0);
    expect(screen.getByText("themes.connect.noAccess.title")).toBeTruthy();
    fireEvent.click(screen.getByText("themes.connect.retry"));
    await tick(0);
    expect(events.onGranted).toHaveBeenCalledOnce();
  });

  it("checks the tier again after a cut, without asking to scan twice", async () => {
    host.checkLink.mockResolvedValue({ ok: true, linked: true });
    host.access.mockResolvedValueOnce({ ok: false, code: "offline", retryAfter: null });
    const events = open();
    await tick(3);
    expect(screen.getByRole("status").textContent).toBe("themes.connect.offline");
    fireEvent.click(screen.getByText("themes.connect.retry"));
    await tick(0);
    expect(host.startLink).toHaveBeenCalledOnce();
    expect(events.onGranted).toHaveBeenCalledOnce();
  });

  it("asks for a new code when Patreon no longer accepts the link", async () => {
    host.access.mockResolvedValueOnce({ ok: true, access: "relink" });
    open(false);
    fireEvent.click(screen.getByText("themes.connect.retry"));
    await tick(0);
    fireEvent.click(screen.getByText("themes.connect.again"));
    await tick(0);
    expect(host.startLink).toHaveBeenCalledOnce();
  });

  it("stops asking once the code has run out, even without a connection", async () => {
    open();
    await tick(0);
    host.checkLink.mockResolvedValue({ ok: false, code: "offline", retryAfter: null });
    await tick(600);
    expect(host.checkLink.mock.calls.length).toBeLessThan(205);
    await tick(63);
    expect(screen.queryByText("BCDF-GHJK")).toBeNull();
    const asked = host.checkLink.mock.calls.length;
    await tick(60);
    expect(host.checkLink).toHaveBeenCalledTimes(asked);
    expect(host.cancelLink.mock.calls[0]).toEqual(["expired", "BCDF-GHJK"]);
  });

  it("still continues when it was approved while the console slept", async () => {
    const events = open();
    await tick(0);
    host.checkLink.mockResolvedValue({ ok: true, linked: true });
    vi.setSystemTime(Date.now() + 3600_000);
    await tick(3);
    expect(events.onGranted).toHaveBeenCalledOnce();
  });

  it("gives the network a moment when the console wakes up after the time ran out", async () => {
    const events = open();
    await tick(0);
    host.checkLink.mockResolvedValue({ ok: false, code: "offline", retryAfter: null });
    vi.setSystemTime(Date.now() + 3600_000);
    await tick(20);
    expect(screen.getByText("BCDF-GHJK")).toBeTruthy();
    host.checkLink.mockResolvedValue({ ok: true, linked: true });
    await tick(3);
    expect(events.onGranted).toHaveBeenCalledOnce();
    expect(host.cancelLink).not.toHaveBeenCalled();
  });

  it("stops asking once it is closed", async () => {
    open();
    await tick(0);
    cleanup();
    await tick(60);
    expect(host.checkLink).not.toHaveBeenCalled();
    expect(host.cancelLink.mock.calls).toEqual([["gone", "BCDF-GHJK"]]);
  });

  it("tells its button from a window that went away, also before there is a code", async () => {
    let answer = (_link: typeof LINK) => {};
    host.startLink.mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    const events = open();
    await tick(0);
    fireEvent.click(screen.getByText("themes.install.confirm.cancel"));
    expect(events.closeModal).toHaveBeenCalledOnce();
    cleanup();
    answer(LINK);
    await tick(60);
    expect(host.cancelLink.mock.calls.slice(-1)).toEqual([["cancelled", "BCDF-GHJK"]]);
    expect(host.checkLink).not.toHaveBeenCalled();
  });
});

describe("signing in on the console itself", () => {
  const openBrowser = async () => {
    const events = open();
    await tick(0);
    fireEvent.click(screen.getByText("themes.connect.browser"));
    cleanup();
    await tick(1);
    return events;
  };

  it("leaves the browser alone on screen, keeps the same code and comes back once linked", async () => {
    const { closeModal, browser } = await openBrowser();
    expect(mocks.openWeb).toHaveBeenCalledExactlyOnceWith(LINK.url);
    expect([closeModal.mock.calls.length, browser.leave.mock.calls.length]).toEqual([1, 1]);
    await tick(6);
    expect(browser.back).not.toHaveBeenCalled();
    host.checkLink.mockResolvedValue({ ok: true, linked: true });
    await tick(60);
    expect(browser.back.mock.calls).toEqual([[]]);
    expect(host.startLink).toHaveBeenCalledOnce();
    expect(host.cancelLink).not.toHaveBeenCalled();
  });

  it("opens the browser once however many times it is pressed", async () => {
    open();
    await tick(0);
    const button = screen.getByText("themes.connect.browser");
    fireEvent.click(button);
    fireEvent.click(button);
    cleanup();
    await tick(1);
    expect(mocks.openWeb).toHaveBeenCalledOnce();
    expect(host.cancelLink).not.toHaveBeenCalled();
  });

  it("goes on when the phone answers just as the browser opens", async () => {
    let answer = (_: unknown) => {};
    host.checkLink.mockReturnValueOnce(new Promise((resolve) => { answer = resolve; }));
    const events = open();
    await tick(3);
    fireEvent.click(screen.getByText("themes.connect.browser"));
    cleanup();
    answer({ ok: true, linked: true });
    await tick(1);
    expect(events.browser.back.mock.calls).toEqual([[]]);
    expect(mocks.openWeb).not.toHaveBeenCalled();
  });

  it("comes back to say why when it is refused", async () => {
    const { browser } = await openBrowser();
    host.checkLink.mockResolvedValue({ ok: false, code: "denied", retryAfter: null });
    await tick(3);
    expect(browser.back.mock.calls).toEqual([["denied"]]);
  });

  it("asks once more when it wakes up after the time ran out", async () => {
    const { browser } = await openBrowser();
    host.checkLink.mockResolvedValue({ ok: true, linked: true });
    vi.setSystemTime(Date.now() + 3600_000);
    await tick(3);
    expect(browser.back.mock.calls).toEqual([[]]);
  });

  it("survives a cut and ends when the code runs out", async () => {
    const { browser } = await openBrowser();
    host.checkLink.mockResolvedValue({ ok: false, code: "offline", retryAfter: null });
    await tick(700);
    const asked = host.checkLink.mock.calls.length;
    await tick(60);
    expect(host.checkLink).toHaveBeenCalledTimes(asked);
    expect(asked).toBeGreaterThan(100);
    expect(host.cancelLink.mock.calls).toEqual([["expired", "BCDF-GHJK"]]);
    expect(browser.back).not.toHaveBeenCalled();
  });

  it("gives way to a new code", async () => {
    const { browser } = await openBrowser();
    open();
    await tick(0);
    expect(host.cancelLink.mock.calls).toEqual([["cancelled", "BCDF-GHJK"]]);
    expect(host.cancelLink.mock.invocationCallOrder[0]).toBeLessThan(host.startLink.mock.invocationCallOrder[1]!);
    host.checkLink.mockResolvedValue({ ok: true, linked: true });
    await tick(3);
    expect(host.checkLink).toHaveBeenCalledOnce();
    expect(browser.back).not.toHaveBeenCalled();
  });
});

describe("withEarlyAccess", () => {
  const theme = { id: "a-theme", linked: true, onStable: true };

  it("only opens a screen when something is missing", async () => {
    const granted = vi.fn();
    await withEarlyAccess(theme, granted, vi.fn(), BROWSER);
    expect(granted).toHaveBeenCalledOnce();
    expect(mocks.showModal).not.toHaveBeenCalled();
    for (const access of ["none", "relink"]) {
      host.access.mockResolvedValueOnce({ ok: true, access });
      await withEarlyAccess(theme, granted, vi.fn(), BROWSER);
      expect(mocks.showModal.mock.lastCall![0].props.link).toBe(access === "relink");
    }
    await withEarlyAccess({ ...theme, linked: false }, granted, vi.fn(), BROWSER);
    expect(mocks.showModal.mock.lastCall![0].props.link).toBe(true);
    expect(granted).toHaveBeenCalledOnce();
  });

  it("does not take a Patreon outage for a missing tier", async () => {
    host.access.mockResolvedValueOnce({ ok: true, access: "unverified" });
    await expect(withEarlyAccess(theme, vi.fn(), vi.fn(), BROWSER)).rejects.toMatchObject({ code: "unverified" });
    expect(mocks.showModal).not.toHaveBeenCalled();
  });
});
