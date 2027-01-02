// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ButtonHTMLAttributes, CSSProperties, ReactNode, Ref } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { theme } from "../theme";
import type { ThemesController } from "../themes/useThemes";

const mocks = vi.hoisted(() => ({
  controller: null as ThemesController | null,
  focusElement: vi.fn((element: HTMLElement | null) => element?.focus()),
  navigate: vi.fn(),
  showModal: vi.fn(),
  patchLabels: {} as Record<string, unknown>,
  actions: [] as unknown[],
}));
vi.mock("@decky/ui", () => ({
  ModalRoot: ({ children, onCancel, onEscKeypress, bAllowFullSize }: { children?: ReactNode; onCancel?: () => void; onEscKeypress?: () => void; bAllowFullSize?: boolean }) => (
    <div data-testid="modal-root" data-allow-full-size={bAllowFullSize ? "true" : "false"}>
      {children}
      <button aria-label="modal-cancel" onClick={onCancel}>cancel</button>
      <button aria-label="modal-escape" onClick={onEscKeypress}>escape</button>
    </div>
  ),
  Focusable: ({ children, style, onClick, ref }: { children?: ReactNode; style?: CSSProperties; onClick?: () => void; ref?: Ref<HTMLDivElement> }) => <div ref={ref} style={style} onClick={onClick}>{children}</div>,
  ButtonItem: ({ children, onClick, disabled }: { children?: ReactNode; onClick?: () => void; disabled?: boolean }) => (
    <button onClick={onClick} disabled={disabled}>{children}</button>
  ),
  DialogButton: ({ children, ...props }: ButtonHTMLAttributes<HTMLButtonElement>) => (
    <button {...props}>{children}</button>
  ),
  Navigation: { Navigate: mocks.navigate },
  showModal: mocks.showModal,
}));
vi.mock("../themes/runtime/navigationAccess", () => ({ createThemeNavigationAccess: () => ({ focus: mocks.focusElement }) }));
vi.mock("../themes/useThemes", () => ({ useThemes: () => mocks.controller }));
vi.mock("../i18n", () => ({ useI18n: () => ({ lang: "en", t: (key: string) => key }) }));
vi.mock("./ThemePatchControl", () => ({
  ThemePatchControl: ({ patch, labels, disabled, onChange }: { patch: { name: string }; labels?: { name: string }; disabled?: boolean; onChange(value: string): void }) => (
    <button disabled={disabled} onClick={() => onChange("No")}>{labels?.name ?? patch.name}</button>
  ),
}));
vi.mock("../themes/useThemePatchLabels", async () => {
  const { useState } = await import("react");
  return { useThemePatchLabels: () => useState(() => mocks.patchLabels)[0] };
});
vi.mock("../themes/useThemeActions", () => ({ useThemeActions: () => mocks.actions }));
vi.mock("./FocusRoot", () => ({ FocusRoot: ({ children }: { children?: ReactNode }) => <div>{children}</div> }));

import { ThemeDetailsModal } from "./ThemeDetailsModal";
import { configureThemeChannelsHost, type ThemeChannelsHost } from "../themes/themeChannels";
import { themeActionsChannel } from "../themes/runtime/themeActions";
import { parseThemeActions } from "../themes/themeActions";

function controller(overrides: Partial<ThemesController> = {}): ThemesController {
  const release = {
    catalogId: "example-theme", cssLoaderName: "Example Theme", publishedVersion: "1.2.3",
    displayName: { es: "Tema", en: "Example Theme", it: "Tema" },
    description: { es: "Descripcion", en: "Description", it: "Descrizione" },
    author: "Example Author", tags: ["dark", "compact"], notes: {}, compatibility: "compatible" as const,
  };
  return {
    loading: false,
    refreshing: false,
    snapshot: { status: "missing", themes: [] },
    cards: [{
      id: "example-theme", release, installed: false, active: false,
      targetVersion: "1.2.3", installable: true, versionRelation: "not-installed", updateAvailable: false,
    }],
    operation: null,
    recoveryBlocked: false,
    recoveryKeptCurrent: false,
    error: null,
    errorCode: null,
    sectionHandoff: null,
    publication: { status: "published", checkedAt: 10, themes: [release] },
    refresh: vi.fn(async () => {}),
    refreshPublication: vi.fn(async () => {}),
    installEarly: vi.fn(async () => false),
    chooseChannel: vi.fn(async () => {}),
    unlinkConnect: vi.fn(async () => {}),
    refreshChannels: vi.fn(async () => {}),
    install: vi.fn(async () => true),
    uninstall: vi.fn(async () => true),
    activate: vi.fn(async () => true),
    deactivate: vi.fn(async () => true),
    setPatch: vi.fn(async () => true),
    cleanUp: vi.fn(async () => true),
    undoCleanup: vi.fn(async () => true),
    ...overrides,
  };
}

function installedController(overrides: Partial<ThemesController> = {}): ThemesController {
  const base = controller();
  const installedTheme = {
    id: "Example Theme", name: "Example Theme", displayName: "Example Theme", version: "1.2.3",
    author: "Example Author", enabled: false, patches: [{
      name: "Motion", defaultValue: "Yes", value: "Yes", options: ["No", "Yes"],
      type: "checkbox" as const, rawType: "checkbox",
    }],
  };
  return controller({
    snapshot: { status: "ready", themes: [installedTheme] },
    cards: [{
      ...base.cards[0], installed: true, installedVersion: "1.2.3",
      cssLoaderTheme: installedTheme, versionRelation: "current",
    }],
    ...overrides,
  });
}

describe("ThemeDetailsModal", () => {
  afterEach(() => { cleanup(); mocks.controller = null; mocks.patchLabels = {}; vi.clearAllMocks(); });

  it.each([
    ["hooandee-duo", true, true, true],
    ["hooandee-duo", true, false, false],
    ["hooandee-duo", false, true, false],
    ["example-theme", true, true, false],
  ])("limits Dock entry to active installed DUO (%s, %s, %s)", (id, installed, active, visible) => {
    const base = controller();
    mocks.controller = controller({ cards: [{ ...base.cards[0], id, installed, active }] });
    render(<ThemeDetailsModal themeId={id} />);
    expect(Boolean(screen.queryByRole("button", { name: "Customize Dock" }))).toBe(visible);
  });

  const inChannel = (offer: object, installedVersion = "1.1.0") => {
    const base = installedController();
    return installedController({
      cards: [{
        ...base.cards[0], installedVersion, early: { version: "1.1.0", installable: true },
        channel: { channel: "early", versions: { stable: "1.0.0", early: "1.1.0" }, action: "none", version: null, source: null, notes: {}, linked: true, hold: null, kept: null, release: null, ...offer },
      }],
    });
  };

  it("asks before going back to an older stable build, and only then changes the channel", async () => {
    mocks.controller = inChannel({});
    const view = render(<ThemeDetailsModal themeId="example-theme" />);
    expect(view.container.querySelector("[data-pdc-theme-early]")).toBeNull();
    fireEvent.click(screen.getByText("themes.channel.stable"));
    expect(mocks.controller.chooseChannel).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("themes.channel.return.cancel"));
    expect(mocks.controller.install).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("themes.channel.stable"));
    await act(async () => { fireEvent.click(screen.getByText("themes.channel.return.ok")); });
    expect(mocks.controller.chooseChannel).toHaveBeenCalledWith("example-theme", "stable");
    expect(mocks.controller.install).toHaveBeenCalledWith("example-theme", { version: "1.0.0" });
  });

  it("moves the focus to the question, because the selector that asked stays on screen", async () => {
    const rects = vi.spyOn(HTMLElement.prototype, "getClientRects").mockReturnValue([{}] as unknown as DOMRectList);
    mocks.controller = inChannel({});
    render(<ThemeDetailsModal themeId="example-theme" />);
    fireEvent.click(screen.getByText("themes.channel.stable"));
    await waitFor(() => expect(mocks.focusElement).toHaveBeenCalledWith(screen.getByText("themes.channel.return.cancel")));
    rects.mockRestore();
  });

  it("changes to stable at once when nothing newer is installed", async () => {
    mocks.controller = inChannel({}, "1.0.0");
    render(<ThemeDetailsModal themeId="example-theme" />);
    await act(async () => { fireEvent.click(screen.getByText("themes.channel.stable")); });
    expect(mocks.controller.chooseChannel).toHaveBeenCalledWith("example-theme", "stable");
    expect(mocks.controller.install).not.toHaveBeenCalled();
  });

  it("says why an early build is off and installs the one that is theirs without asking for access", async () => {
    mocks.controller = inChannel({ versions: { early: "1.1.0" }, hold: { version: "1.1.0", reason: "no_access" }, kept: "1.0.0" });
    render(<ThemeDetailsModal themeId="example-theme" />);
    expect(screen.getByText("themes.hold.noAccess")).toBeTruthy();
    expect((screen.getByText("themes.action.activate").closest("button") as HTMLButtonElement).disabled).toBe(true);
    await act(async () => { fireEvent.click(screen.getByText(/^themes\.hold\.install/)); });
    expect(mocks.controller.install).toHaveBeenCalledWith("example-theme", { version: "1.0.0" });
    expect(mocks.showModal).not.toHaveBeenCalled();
  });

  it("asks to link again when that is what is missing", async () => {
    mocks.controller = inChannel({ versions: { early: "1.1.0" }, linked: false, hold: { version: "1.1.0", reason: "unlinked" } });
    render(<ThemeDetailsModal themeId="example-theme" />);
    await act(async () => { fireEvent.click(screen.getByText("themes.connect.title")); });
    expect(mocks.showModal).toHaveBeenCalledOnce();
  });

  it("goes on with what was asked once linked in the browser, or says why not", async () => {
    const access = vi.fn(async () => ({ ok: true, access: "granted" }));
    const release = configureThemeChannelsHost({ access } as unknown as ThemeChannelsHost);
    mocks.controller = inChannel({ channel: "stable", linked: false }, "1.0.0");
    const granted = vi.fn(async () => {});
    await act(async () => { render(<ThemeDetailsModal themeId="example-theme" resume={{ granted }} />); });
    expect(granted).toHaveBeenCalledOnce();
    expect(mocks.controller.refreshChannels).toHaveBeenCalled();
    cleanup();
    await act(async () => { render(<ThemeDetailsModal themeId="example-theme" resume={{ granted, refusal: "denied" }} />); });
    expect(screen.getByText("themes.connect.denied")).toBeTruthy();
    expect(granted).toHaveBeenCalledOnce();
    expect(mocks.showModal).not.toHaveBeenCalled();
    release();
  });

  it("asks to link before entering early, without changing the channel", async () => {
    mocks.controller = inChannel({ channel: "stable", linked: false }, "1.0.0");
    render(<ThemeDetailsModal themeId="example-theme" />);
    await act(async () => { fireEvent.click(screen.getByText("themes.channel.early")); });
    expect(mocks.showModal).toHaveBeenCalledOnce();
    expect(mocks.controller.chooseChannel).not.toHaveBeenCalled();
    expect(screen.queryByText("themes.channel.unlink")).toBeNull();
  });

  it("offers an early access build only from a file, and names a rejected one", () => {
    const base = controller();
    const installEarly = vi.fn(async () => true);
    mocks.controller = controller({
      snapshot: { status: "ready", themes: [] },
      cards: [{ ...base.cards[0], installable: false, targetVersion: undefined, earlyOnly: true, early: { version: "0.3.0", installable: true } }],
      installEarly,
    });
    const view = render(<ThemeDetailsModal themeId="example-theme" />);
    expect(view.container.querySelector("[data-pdc-theme-early]")).not.toBeNull();
    expect(screen.queryByText(/themes.action.install$/)).toBeNull();
    expect(screen.queryByText("themes.early.update")).toBeNull();
    fireEvent.click(screen.getByText(/themes.early.install/));
    expect(installEarly).toHaveBeenCalledWith("example-theme");
    cleanup();
    mocks.controller = { ...mocks.controller!, error: "x", errorCode: "unknown_archive" };
    render(<ThemeDetailsModal themeId="example-theme" />);
    expect(screen.getByText("themes.early.rejected")).toBeTruthy();
    cleanup();
    mocks.controller = { ...mocks.controller!, errorThemeId: "another-theme" };
    render(<ThemeDetailsModal themeId="example-theme" />);
    expect(screen.queryByText("themes.early.rejected")).toBeNull();
  });

  it("says a newer early build is out and points at installing it from a file", () => {
    const base = controller();
    mocks.controller = controller({
      snapshot: { status: "ready", themes: [] },
      cards: [{
        ...base.cards[0], installed: true, installedVersion: "0.2.0", installable: false, targetVersion: undefined,
        earlyOnly: true, early: { version: "0.3.0", installable: true }, earlyUpdateAvailable: true,
      }],
    });
    render(<ThemeDetailsModal themeId="example-theme" />);
    expect(screen.getByText("themes.early.update")).toBeTruthy();
    expect(screen.getByText(/themes.early.install/)).toBeTruthy();
    expect(screen.queryByText("themes.update.ready")).toBeNull();
  });

  it("keeps working when its card disappears while the catalog refreshes", () => {
    mocks.controller = installedController();
    const view = render(<ThemeDetailsModal themeId="example-theme" />);

    mocks.controller = { ...mocks.controller, cards: [] };
    expect(() => view.rerender(<ThemeDetailsModal themeId="example-theme" />)).not.toThrow();
    expect(screen.getByText("themes.details.unavailable")).toBeTruthy();
  });

  it("names an installed theme's options with the labels it ships, in the Panel language", () => {
    mocks.patchLabels = { Motion: { name: { en: "Floating covers", es: "Flotación" }, values: {} } };
    mocks.controller = installedController();
    render(<ThemeDetailsModal themeId="example-theme" />);

    expect(screen.getByRole("button", { name: "Floating covers" })).toBeTruthy();
  });

  it("keeps published details visible and offers Decky Store when CSS Loader is missing", () => {
    mocks.controller = controller();
    render(<ThemeDetailsModal themeId="example-theme" />);

    expect(screen.getByText("Example Theme")).toBeTruthy();
    expect(screen.getByText("Description")).toBeTruthy();
    expect(screen.getByText("themes.cssLoader.missing")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "themes.cssLoader.openStore" }));
    expect(mocks.navigate).toHaveBeenCalledWith("/decky/store");
  });

  it("keeps only version metadata in the simplified header", () => {
    mocks.controller = controller();
    render(<ThemeDetailsModal themeId="example-theme" />);

    expect(screen.getByText("themes.version.published")).toBeTruthy();
    expect(screen.queryByText("themes.details.eyebrow")).toBeNull();
    expect(screen.queryByText("Example Author")).toBeNull();
    expect(screen.queryByText("#dark")).toBeNull();
    expect(screen.queryByText("#compact")).toBeNull();
    expect(screen.queryByText("themes.remote.notes")).toBeNull();
  });

  it("uses the HOOANDEE cover behind the modal title with a readability gradient", () => {
    const base = controller();
    const release = {
      ...base.cards[0].release,
      catalogId: "hooandee-gallery",
      cssLoaderName: "Hooandee Gallery",
      displayName: { es: "HOOANDEE", en: "HOOANDEE", it: "HOOANDEE" },
    };
    mocks.controller = controller({
      cards: [{ ...base.cards[0], id: "hooandee-gallery", release }],
      publication: { status: "published", checkedAt: 10, themes: [release] },
    });

    render(<ThemeDetailsModal themeId="hooandee-gallery" />);

    expect(screen.getByRole("heading", { name: "HOOANDEE" })).toBeTruthy();
    expect(screen.getByTestId("theme-details-cover").getAttribute("alt")).toBe("");
    expect(screen.getByTestId("theme-details-cover").style.inset).toBe("-2px");
    expect(screen.getByTestId("theme-details-cover").style.width).toBe("calc(100% + 4px)");
    expect(screen.getByTestId("theme-details-cover-gradient")).toBeTruthy();
    expect(screen.getByTestId("theme-details-cover-copy").closest("header")?.style.textShadow).not.toBe("");
  });

  it("keeps generic themes neutral and falls back if the HOOANDEE cover fails", () => {
    mocks.controller = controller();
    const view = render(<ThemeDetailsModal themeId="example-theme" />);

    expect(screen.queryByTestId("theme-details-cover")).toBeNull();

    const base = controller();
    const release = {
      ...base.cards[0].release,
      catalogId: "hooandee-gallery",
      cssLoaderName: "Hooandee Gallery",
    };
    mocks.controller = controller({
      cards: [{ ...base.cards[0], id: "hooandee-gallery", release }],
      publication: { status: "published", checkedAt: 10, themes: [release] },
    });
    view.rerender(<ThemeDetailsModal themeId="hooandee-gallery" />);
    fireEvent.error(screen.getByTestId("theme-details-cover"));

    expect(screen.queryByTestId("theme-details-cover")).toBeNull();
    expect(screen.queryByTestId("theme-details-cover-gradient")).toBeNull();
  });

  it("uses full-size layout only when installed settings need the space", () => {
    mocks.controller = controller({
      snapshot: { status: "ready", themes: [] },
    });
    const view = render(<ThemeDetailsModal themeId="example-theme" />);

    expect(screen.getByTestId("modal-root").getAttribute("data-allow-full-size")).toBe("false");

    const base = controller();
    const installedTheme = {
      id: "Example Theme", name: "Example Theme", displayName: "Example Theme", version: "1.2.3",
      author: "Example Author", enabled: false, patches: [{
        name: "Motion", defaultValue: "Yes", value: "Yes", options: ["No", "Yes"],
        type: "checkbox" as const, rawType: "checkbox",
      }],
    };
    mocks.controller = controller({
      snapshot: { status: "ready", themes: [installedTheme] },
      cards: [{ ...base.cards[0], installed: true, installedVersion: "1.2.3", cssLoaderTheme: installedTheme, versionRelation: "current" }],
    });
    view.rerender(<ThemeDetailsModal themeId="example-theme" />);

    expect(screen.getByTestId("modal-root").getAttribute("data-allow-full-size")).toBe("true");
  });

  it("labels cached metadata as offline and retries publication", () => {
    const refreshPublication = vi.fn(async () => {});
    const base = controller();
    mocks.controller = controller({
      publication: { status: "cached", checkedAt: 10, themes: [base.cards[0].release], code: "offline", retryable: true },
      refreshPublication,
    });
    render(<ThemeDetailsModal themeId="example-theme" />);

    expect(screen.getByText("themes.remote.cached")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "themes.remote.retry" }));
    expect(refreshPublication).toHaveBeenCalledOnce();
  });

  it("replaces the ready offer with one compact, safely ordered confirmation", () => {
    const install = vi.fn(async () => true);
    mocks.controller = controller({
      snapshot: { status: "ready", themes: [] },
      install,
    });
    render(<ThemeDetailsModal themeId="example-theme" />);

    const header = screen.getByRole("heading").closest("header") as HTMLElement;
    fireEvent.click(within(header).getByRole("button", { name: "themes.action.install" }));
    expect(screen.queryByRole("button", { name: "themes.action.install" })).toBeNull();

    const confirmation = screen.getByRole("group", { name: "themes.install.confirm.title" });
    expect(within(confirmation).getByText("themes.remote.card.version")).toBeTruthy();
    expect(within(confirmation).getAllByRole("button").map((button) => button.textContent)).toEqual([
      "themes.install.confirm.cancel",
      "themes.install.confirm.ok",
    ]);
    const primaryAction = within(confirmation).getByRole("button", { name: "themes.install.confirm.ok" });
    expect(primaryAction.querySelector('svg[aria-hidden="true"]')).toBeTruthy();

    fireEvent.click(primaryAction);
    expect(install).toHaveBeenCalledWith("example-theme", { version: "1.2.3" });
  });

  it("keeps local cancellation available if another theme operation starts", () => {
    mocks.controller = controller({
      snapshot: { status: "ready", themes: [] },
    });
    const view = render(<ThemeDetailsModal themeId="example-theme" />);

    fireEvent.click(screen.getByRole("button", { name: "themes.action.install" }));
    mocks.controller = controller({
      snapshot: { status: "ready", themes: [] },
      operation: { kind: "activating", themeId: "another-theme" },
    });
    view.rerender(<ThemeDetailsModal themeId="example-theme" />);

    const cancel = screen.getByRole("button", { name: "themes.install.confirm.cancel" });
    expect((cancel as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(cancel);
    expect(screen.getByRole("button", { name: "themes.action.install" })).toBeTruthy();
  });

  it("uses Escape to restore the offer before closing the modal", () => {
    const closeModal = vi.fn();
    mocks.controller = controller({
      snapshot: { status: "ready", themes: [] },
    });
    render(<ThemeDetailsModal themeId="example-theme" closeModal={closeModal} />);

    fireEvent.click(screen.getByRole("button", { name: "themes.action.install" }));
    fireEvent.click(screen.getByRole("button", { name: "modal-escape" }));
    expect(screen.getByRole("button", { name: "themes.action.install" })).toBeTruthy();
    expect(closeModal).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "modal-escape" }));
    expect(closeModal).toHaveBeenCalledOnce();
  });

  it("confirms an update with its exact published version", () => {
    const install = vi.fn(async () => true);
    const base = controller();
    const installedTheme = {
      id: "Example Theme", name: "Example Theme", displayName: "Example Theme", version: "1.2.2",
      author: "Example Author", enabled: true, patches: [],
    };
    mocks.controller = controller({
      snapshot: { status: "ready", themes: [installedTheme] },
      cards: [{
        ...base.cards[0], installed: true, active: true, installedVersion: "1.2.2",
        targetVersion: "1.2.3", updateAvailable: true, versionRelation: "update-available",
        cssLoaderTheme: installedTheme,
      }],
      install,
    });
    render(<ThemeDetailsModal themeId="example-theme" />);

    fireEvent.click(screen.getByRole("button", { name: "themes.action.update" }));
    const confirmation = screen.getByRole("group", { name: "themes.update.confirm.title" });
    expect(within(confirmation).getByText("themes.remote.card.version")).toBeTruthy();
    fireEvent.click(within(confirmation).getByRole("button", { name: "themes.update.confirm.ok" }));

    expect(install).toHaveBeenCalledWith("example-theme", { version: "1.2.3" });
  });

  it("does not consume cancel after the confirmed version becomes stale", () => {
    const closeModal = vi.fn();
    mocks.controller = controller({
      snapshot: { status: "ready", themes: [] },
    });
    const view = render(<ThemeDetailsModal themeId="example-theme" closeModal={closeModal} />);

    fireEvent.click(screen.getByRole("button", { name: "themes.action.install" }));
    expect(screen.getByRole("group", { name: "themes.install.confirm.title" })).toBeTruthy();

    const next = controller({
      snapshot: { status: "ready", themes: [] },
    });
    mocks.controller = {
      ...next,
      cards: [{ ...next.cards[0], targetVersion: "1.2.4" }],
    };
    view.rerender(<ThemeDetailsModal themeId="example-theme" closeModal={closeModal} />);

    expect(screen.queryByRole("group", { name: "themes.install.confirm.title" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "modal-cancel" }));
    expect(closeModal).toHaveBeenCalledOnce();
  });

  it("does not offer install or removal while CSS Loader is not ready", () => {
    mocks.controller = controller();
    render(<ThemeDetailsModal themeId="example-theme" />);

    expect(screen.queryByRole("button", { name: "themes.action.install" })).toBeNull();
    expect(screen.queryByRole("button", { name: "themes.action.delete" })).toBeNull();
  });

  it("places a muted removal action after the installed theme patches", () => {
    mocks.controller = installedController();
    render(<ThemeDetailsModal themeId="example-theme" />);

    const patch = screen.getByRole("button", { name: "Motion" });
    const remove = screen.getByRole("button", { name: "themes.action.delete" });
    expect(patch.compareDocumentPosition(remove) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(remove.parentElement?.style.marginBottom).toBe(`${theme.space.sm}px`);
    expect(remove.style.color).toBe("rgba(255, 255, 255, 0.45)");
    expect(remove.querySelector('svg[aria-hidden="true"]')).toBeTruthy();
  });

  it("disables removal during another operation or blocked recovery", () => {
    mocks.controller = installedController({ operation: { kind: "activating", themeId: "another-theme" } });
    const view = render(<ThemeDetailsModal themeId="example-theme" />);
    expect((screen.getByRole("button", { name: "themes.action.delete" }) as HTMLButtonElement).disabled).toBe(true);

    mocks.controller = installedController({ recoveryBlocked: true });
    view.rerender(<ThemeDetailsModal themeId="example-theme" />);
    expect((screen.getByRole("button", { name: "themes.action.delete" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows the deleting state for the current theme", () => {
    mocks.controller = installedController({ operation: { kind: "uninstalling", themeId: "example-theme" } });
    render(<ThemeDetailsModal themeId="example-theme" />);

    const remove = screen.getByRole("button", { name: "themes.action.deleting" });
    expect((remove as HTMLButtonElement).disabled).toBe(true);
  });

  it("replaces removal with a destructive confirmation in the same final position", () => {
    mocks.controller = installedController();
    render(<ThemeDetailsModal themeId="example-theme" />);

    fireEvent.click(screen.getByRole("button", { name: "themes.action.delete" }));

    expect(screen.queryByRole("button", { name: "themes.action.delete" })).toBeNull();
    const patch = screen.getByRole("button", { name: "Motion" });
    const confirmation = screen.getByRole("group", { name: "themes.delete.confirm.title" });
    expect(patch.compareDocumentPosition(confirmation) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const primary = within(confirmation).getByRole("button", { name: "themes.delete.confirm.ok" });
    expect(primary.style.background).toBe(theme.color.warn);
    expect(within(confirmation).getByRole("button", { name: "themes.install.confirm.cancel" })).toBeTruthy();
  });

  it("shows the destructive icon only inside the confirmation CTA", () => {
    mocks.controller = installedController();
    render(<ThemeDetailsModal themeId="example-theme" />);

    fireEvent.click(screen.getByRole("button", { name: "themes.action.delete" }));

    const confirmation = screen.getByRole("group", { name: "themes.delete.confirm.title" });
    const primary = within(confirmation).getByRole("button", { name: "themes.delete.confirm.ok" });
    expect(confirmation.querySelectorAll("svg")).toHaveLength(1);
    expect(primary.querySelector("svg")).toBeTruthy();
  });

  it("centers the destructive confirmation actions without the removed icon offset", () => {
    mocks.controller = installedController();
    render(<ThemeDetailsModal themeId="example-theme" />);

    fireEvent.click(screen.getByRole("button", { name: "themes.action.delete" }));

    const confirmation = screen.getByRole("group", { name: "themes.delete.confirm.title" });
    const primary = within(confirmation).getByRole("button", { name: "themes.delete.confirm.ok" });
    expect(primary.parentElement?.style.marginLeft).toBe("0px");
  });

  it("uses Escape to restore removal before closing the modal", () => {
    const closeModal = vi.fn();
    mocks.controller = installedController();
    render(<ThemeDetailsModal themeId="example-theme" closeModal={closeModal} />);

    fireEvent.click(screen.getByRole("button", { name: "themes.action.delete" }));
    fireEvent.click(screen.getByRole("button", { name: "modal-escape" }));
    expect(screen.getByRole("button", { name: "themes.action.delete" })).toBeTruthy();
    expect(closeModal).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "modal-escape" }));
    expect(closeModal).toHaveBeenCalledOnce();
  });

  it("confirms removal exactly once with the catalog theme id", () => {
    const uninstall = vi.fn(async () => true);
    mocks.controller = installedController({ uninstall });
    render(<ThemeDetailsModal themeId="example-theme" />);

    fireEvent.click(screen.getByRole("button", { name: "themes.action.delete" }));
    fireEvent.click(screen.getByRole("button", { name: "themes.delete.confirm.ok" }));

    expect(uninstall).toHaveBeenCalledOnce();
    expect(uninstall).toHaveBeenCalledWith("example-theme");
  });

  it("keeps the modal open and moves gamepad focus to install after removal", () => {
    const uninstall = vi.fn(async () => true);
    mocks.controller = installedController({ uninstall });
    const view = render(<ThemeDetailsModal themeId="example-theme" />);

    fireEvent.click(screen.getByRole("button", { name: "themes.action.delete" }));
    fireEvent.click(screen.getByRole("button", { name: "themes.delete.confirm.ok" }));
    const next = controller({
      snapshot: { status: "ready", themes: [] },
    });
    mocks.controller = next;
    view.rerender(<ThemeDetailsModal themeId="example-theme" />);

    const install = screen.getByRole("button", { name: "themes.action.install" });
    expect(screen.getByTestId("modal-root")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "themes.action.delete" })).toBeNull();
    expect(mocks.focusElement).toHaveBeenLastCalledWith(install);
    expect(document.activeElement).toBe(install);
  });

  it("moves focus to the heading without offering an incompatible theme after removal", () => {
    const installed = installedController();
    const incompatibleRelease = {
      ...installed.cards[0].release,
      compatibility: "incompatible-panel" as const,
    };
    mocks.controller = {
      ...installed,
      cards: [{
        ...installed.cards[0], release: incompatibleRelease, installable: false,
        targetVersion: undefined, versionRelation: "unknown",
      }],
      publication: { status: "published", checkedAt: 10, themes: [incompatibleRelease] },
    };
    const view = render(<ThemeDetailsModal themeId="example-theme" />);

    fireEvent.click(screen.getByRole("button", { name: "themes.action.delete" }));
    fireEvent.click(screen.getByRole("button", { name: "themes.delete.confirm.ok" }));
    const next = controller({
      snapshot: { status: "ready", themes: [] },
      cards: [{
        ...controller().cards[0], release: incompatibleRelease, installable: false,
        targetVersion: undefined, versionRelation: "not-installed",
      }],
      publication: { status: "published", checkedAt: 10, themes: [incompatibleRelease] },
    });
    mocks.controller = next;
    view.rerender(<ThemeDetailsModal themeId="example-theme" />);

    const heading = screen.getByRole("heading", { name: "Example Theme" });
    expect(screen.queryByRole("button", { name: "themes.action.install" })).toBeNull();
    expect(mocks.focusElement).toHaveBeenLastCalledWith(heading);
    expect(document.activeElement).toBe(heading);
  });

  it("explains which theme gave up its sections after an activation", () => {
    mocks.controller = installedController({ sectionHandoff: { owner: "Luminous Atlas", others: ["Gallery"] } });
    render(<ThemeDetailsModal themeId="example-theme" />);

    expect(screen.getByText("themes.operation.sectionHandoff")).toBeTruthy();
  });

  it("shows the existing failure warning and restores removal", () => {
    const uninstall = vi.fn(async () => false);
    mocks.controller = installedController({ uninstall });
    const view = render(<ThemeDetailsModal themeId="example-theme" />);

    fireEvent.click(screen.getByRole("button", { name: "themes.action.delete" }));
    fireEvent.click(screen.getByRole("button", { name: "themes.delete.confirm.ok" }));
    mocks.controller = installedController({
      error: "CSS Loader did not confirm removal",
      errorCode: "verification_failed",
      uninstall,
    });
    view.rerender(<ThemeDetailsModal themeId="example-theme" />);

    expect(screen.getByRole("alert").textContent).toContain("themes.operation.failed");
    expect(screen.getByRole("alert").textContent).toContain("themes.operation.code");
    expect((screen.getByRole("button", { name: "themes.action.delete" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("renders installed patches and delegates activation/readback mutations", () => {
    const activate = vi.fn(async () => true);
    const setPatch = vi.fn(async () => true);
    const base = controller();
    const installedTheme = {
      id: "Example Theme", name: "Example Theme", displayName: "Example Theme", version: "1.2.3",
      author: "Example Author", enabled: false, patches: [{
        name: "Motion", defaultValue: "Yes", value: "Yes", options: ["No", "Yes"],
        type: "checkbox" as const, rawType: "checkbox",
      }],
    };
    mocks.controller = controller({
      snapshot: { status: "ready", themes: [installedTheme] },
      cards: [{ ...base.cards[0], installed: true, installedVersion: "1.2.3", cssLoaderTheme: installedTheme, versionRelation: "current" }],
      activate,
      setPatch,
    });
    render(<ThemeDetailsModal themeId="example-theme" />);

    expect(screen.getByText("themes.version.installed")).toBeTruthy();
    expect(screen.getByText("themes.version.published")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "themes.action.activate" }));
    fireEvent.click(screen.getByRole("button", { name: "Motion" }));
    expect(activate).toHaveBeenCalledWith("example-theme");
    expect(setPatch).toHaveBeenCalledWith("example-theme", "Motion", "No");
  });

  it("disables activation for an incompatible installed release", () => {
    const base = controller();
    const installedTheme = {
      id: "Example Theme", name: "Example Theme", displayName: "Example Theme", version: "1.2.3",
      author: "Example Author", enabled: false, patches: [],
    };
    const incompatibleRelease = {
      ...base.cards[0].release,
      compatibility: "incompatible-panel" as const,
    };
    mocks.controller = controller({
      snapshot: { status: "ready", themes: [installedTheme] },
      cards: [{
        ...base.cards[0], release: incompatibleRelease, installed: true,
        installedVersion: "1.2.3", cssLoaderTheme: installedTheme, versionRelation: "unknown",
        installable: false, targetVersion: undefined,
      }],
      publication: { status: "published", checkedAt: 10, themes: [incompatibleRelease] },
    });
    render(<ThemeDetailsModal themeId="example-theme" />);

    expect((screen.getByRole("button", { name: "themes.action.activate" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("allows deactivation when an active catalog release becomes incompatible", () => {
    const deactivate = vi.fn(async () => true);
    const base = controller();
    const installedTheme = {
      id: "Example Theme", name: "Example Theme", displayName: "Example Theme", version: "1.2.3",
      author: "Example Author", enabled: true, patches: [],
    };
    const incompatibleRelease = {
      ...base.cards[0].release,
      compatibility: "incompatible-panel" as const,
    };
    mocks.controller = controller({
      snapshot: { status: "ready", themes: [installedTheme] },
      cards: [{
        ...base.cards[0], release: incompatibleRelease, installed: true, active: true,
        installedVersion: "1.2.3", cssLoaderTheme: installedTheme, versionRelation: "unknown",
        installable: false, targetVersion: undefined,
      }],
      publication: { status: "published", checkedAt: 10, themes: [incompatibleRelease] },
      deactivate,
    });
    render(<ThemeDetailsModal themeId="example-theme" />);

    const button = screen.getByRole("button", { name: "themes.action.deactivate" });
    expect((button as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(button);
    expect(deactivate).toHaveBeenCalledWith("example-theme");
  });

  // PDC-AHYE: the button turned into "Deactivate" under the cursor and the next press, 1.4–2.3 s
  // after each activation, switched the theme off again before it could be seen.
  it("holds a fresh activation against the next press, then allows deactivation", async () => {
    vi.useFakeTimers();
    try {
      const deactivate = vi.fn(async () => true);
      const base = controller();
      const installedTheme = {
        id: "Example Theme", name: "Example Theme", displayName: "Example Theme", version: "1.2.3",
        author: "Example Author", enabled: false, patches: [],
      };
      const installedCard = { ...base.cards[0], installed: true, installedVersion: "1.2.3", cssLoaderTheme: installedTheme, versionRelation: "current" as const };
      const activeController = controller({
        snapshot: { status: "ready", themes: [{ ...installedTheme, enabled: true }] },
        cards: [{ ...installedCard, active: true, cssLoaderTheme: { ...installedTheme, enabled: true } }],
        deactivate,
      });
      mocks.controller = controller({
        snapshot: { status: "ready", themes: [installedTheme] },
        cards: [installedCard],
        activate: vi.fn(async () => {
          mocks.controller = activeController;
          return true;
        }),
        deactivate,
      });
      const view = render(<ThemeDetailsModal themeId="example-theme" />);

      fireEvent.click(screen.getByRole("button", { name: "themes.action.activate" }));
      await act(async () => {});
      view.rerender(<ThemeDetailsModal themeId="example-theme" />);
      fireEvent.click(screen.getByRole("button", { name: "themes.action.activated" }));
      expect(deactivate).not.toHaveBeenCalled();

      await act(async () => { vi.advanceTimersByTime(4000); });
      fireEvent.click(screen.getByRole("button", { name: "themes.action.deactivate" }));
      expect(deactivate).toHaveBeenCalledWith("example-theme");
    } finally {
      vi.useRealTimers();
    }
  });

  it("uses Panel tokens instead of theme-owned chrome variables", () => {
    mocks.controller = controller();
    render(<ThemeDetailsModal themeId="example-theme" />);
    const css = screen.getByTestId("theme-settings-content").querySelector("style")?.textContent ?? "";
    expect(css).not.toContain("--hdg-");
    expect(css).toContain("[data-pdc-theme-settings]");
  });

  describe("theme actions", () => {
    const RESET_HOME = parseThemeActions([{
      id: "reset-home",
      label: { es: "Restablecer menú principal", en: "Reset home screen" },
      description: { en: "Back to the original layout." },
      confirm: { en: "Reset the home screen?" },
      destructive: true,
    }, { id: "reload-art", label: { en: "Reload covers" } }]);
    let unsubscribe: (() => void) | null = null;

    afterEach(() => { unsubscribe?.(); unsubscribe = null; mocks.actions = []; });

    function activeController(): ThemesController {
      const base = installedController();
      return { ...base, cards: [{ ...base.cards[0], active: true }] };
    }

    it("asks before a confirmable action and delivers its id to the theme's runtime only once confirmed", () => {
      const received: string[] = [];
      const other = vi.fn();
      unsubscribe = themeActionsChannel.subscribe("example-theme", (id) => received.push(id));
      const offOther = themeActionsChannel.subscribe("another-theme", other);
      mocks.actions = [...RESET_HOME];
      mocks.controller = activeController();
      render(<ThemeDetailsModal themeId="example-theme" />);

      expect(screen.getByText("themes.actions.title")).toBeTruthy();
      expect(screen.getByText("Back to the original layout.")).toBeTruthy();
      fireEvent.click(screen.getByRole("button", { name: "Reset home screen" }));
      const confirmation = screen.getByRole("group", { name: "Reset the home screen?" });
      expect(received).toEqual([]);
      fireEvent.click(within(confirmation).getByRole("button", { name: "themes.install.confirm.cancel" }));
      expect(received).toEqual([]);

      fireEvent.click(screen.getByRole("button", { name: "Reset home screen" }));
      fireEvent.click(within(screen.getByRole("group", { name: "Reset the home screen?" })).getByRole("button", { name: "Reset home screen" }));
      expect(received).toEqual(["reset-home"]);
      expect(other).not.toHaveBeenCalled();
      expect(screen.getByText("themes.actions.sent")).toBeTruthy();
      offOther();
    });

    it("fires an action without a confirmation straight away", () => {
      const listener = vi.fn();
      unsubscribe = themeActionsChannel.subscribe("example-theme", listener);
      mocks.actions = [...RESET_HOME];
      mocks.controller = activeController();
      render(<ThemeDetailsModal themeId="example-theme" />);

      fireEvent.click(screen.getByRole("button", { name: "Reload covers" }));
      expect(listener).toHaveBeenCalledWith("reload-art");
      expect(screen.queryByRole("group", { name: /Reset/ })).toBeNull();
    });

    it("always asks before a destructive action, with Panel's wording when the theme gives none", () => {
      const listener = vi.fn();
      unsubscribe = themeActionsChannel.subscribe("example-theme", listener);
      mocks.actions = [...parseThemeActions([{ id: "wipe", label: { en: "Wipe layout" }, destructive: true }])];
      mocks.controller = activeController();
      render(<ThemeDetailsModal themeId="example-theme" />);

      fireEvent.click(screen.getByRole("button", { name: "Wipe layout" }));
      expect(listener).not.toHaveBeenCalled();
      const confirmation = screen.getByRole("group", { name: "themes.actions.confirm.title" });
      expect(within(confirmation).getByText("themes.actions.confirm.desc")).toBeTruthy();
      fireEvent.click(within(confirmation).getByRole("button", { name: "Wipe layout" }));
      expect(listener).toHaveBeenCalledWith("wipe");
    });

    it("disables actions and says why while the theme is off or its runtime is not listening", () => {
      mocks.actions = [...RESET_HOME];
      mocks.controller = installedController();
      render(<ThemeDetailsModal themeId="example-theme" />);
      expect((screen.getByRole("button", { name: "Reset home screen" }) as HTMLButtonElement).disabled).toBe(true);
      expect(screen.getByText("themes.actions.inactive")).toBeTruthy();
      cleanup();

      mocks.controller = activeController();
      render(<ThemeDetailsModal themeId="example-theme" />);
      expect((screen.getByRole("button", { name: "Reset home screen" }) as HTMLButtonElement).disabled).toBe(true);
      expect(screen.getByText("themes.actions.notListening")).toBeTruthy();

      act(() => { unsubscribe = themeActionsChannel.subscribe("example-theme", () => {}); });
      expect((screen.getByRole("button", { name: "Reset home screen" }) as HTMLButtonElement).disabled).toBe(false);
      expect(screen.queryByText("themes.actions.notListening")).toBeNull();
    });

    it("says so when the theme's listener throws", () => {
      unsubscribe = themeActionsChannel.subscribe("example-theme", () => { throw new Error("boom"); });
      const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
      mocks.actions = [...RESET_HOME];
      mocks.controller = activeController();
      render(<ThemeDetailsModal themeId="example-theme" />);
      fireEvent.click(screen.getByRole("button", { name: "Reload covers" }));
      expect(screen.getByText("themes.actions.failed")).toBeTruthy();
      warn.mockRestore();
    });

    it("shows no actions section for a theme that declares none", () => {
      mocks.controller = activeController();
      render(<ThemeDetailsModal themeId="example-theme" />);
      expect(screen.queryByText("themes.actions.title")).toBeNull();
    });
  });
});
