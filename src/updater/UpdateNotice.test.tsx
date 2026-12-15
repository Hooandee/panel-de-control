// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { UpdateInfo } from "../api";

vi.mock("@decky/ui", () => ({
  Focusable: ({ onActivate, children, ...props }: any) => (
    <div {...props} onKeyDown={(event) => { if (event.key === "Enter") onActivate?.(); }}>{children}</div>
  ),
  showModal: vi.fn(),
}));
vi.mock("../api", () => ({ getUiPrefs: vi.fn(async () => ({})), setUiPrefs: vi.fn(async () => true) }));
vi.mock("./useUpdate", () => ({ useUpdate: vi.fn() }));
vi.mock("../components/FocusRoot", () => ({ FocusRoot: ({ children }: any) => children }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));

import { showModal } from "@decky/ui";
import { setUiPrefs } from "../api";
let UpdateNotice: typeof import("./UpdateNotice").UpdateNotice;
let UpdateModal: typeof import("./UpdateModal").UpdateModal;
const info: UpdateInfo = { current: "0.63.0", latest: "0.64.0", has_update: true, notes: "Release notes", download_url: "", error: "" };

beforeEach(async () => {
  window.localStorage.clear();
  vi.resetModules();
  vi.clearAllMocks();
  ({ UpdateNotice } = await import("./UpdateNotice"));
  ({ UpdateModal } = await import("./UpdateModal"));
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers(); });
const tray = (updateInfo: UpdateInfo | null = info) => <UpdateNotice lang="es" info={updateInfo} status="idle" />;

describe("UpdateNotice", () => {
  it("shows real update versions and a polite status", () => {
    render(tray());
    expect(screen.getByText("Nueva versión disponible")).toBeTruthy();
    expect(screen.getByText("v0.63.0 → v0.64.0")).toBeTruthy();
    expect(screen.getByRole("status").getAttribute("aria-live")).toBe("polite");
  });

  it.each([null, { ...info, has_update: false }])("stays absent without an available update: %j", (value) => {
    const { container } = render(tray(value));
    expect(container.innerHTML).toBe("");
  });

  it.each(["installing", "done"] as const)("stays absent while %s", (status) => {
    const { container } = render(<UpdateNotice lang="es" info={info} status={status} />);
    expect(container.innerHTML).toBe("");
  });

  it.each(["touch", "gamepad"])("opens the existing modal with %s", (input) => {
    render(tray());
    const button = screen.getByRole("button", { name: "Actualizar" });
    if (input === "gamepad") fireEvent.keyDown(button, { key: "Enter" });
    else fireEvent.click(button);
    expect(showModal).toHaveBeenCalledOnce();
    const modal = vi.mocked(showModal).mock.calls[0][0] as any;
    expect(modal.type).toBe(UpdateModal);
    expect(modal.props).toEqual({ lang: "es", latest: "0.64.0", notes: "Release notes" });
  });

  it("opens a single modal when activated twice synchronously", () => {
    render(tray());
    const button = screen.getByRole("button", { name: "Actualizar" });
    fireEvent.click(button);
    fireEvent.click(button);
    expect(showModal).toHaveBeenCalledOnce();
  });

  it("hides during installation and returns on error", () => {
    const view = render(tray());
    view.rerender(<UpdateNotice lang="es" info={info} status="installing" />);
    expect(view.container.innerHTML).toBe("");
    view.rerender(<UpdateNotice lang="es" info={info} status="error" />);
    expect(screen.getByRole("button", { name: "Actualizar" })).toBeTruthy();
    view.rerender(<UpdateNotice lang="es" info={info} status="done" />);
    expect(view.container.innerHTML).toBe("");
  });

  it("shows a newer release again after dismissing the previous one", () => {
    const view = render(tray());
    fireEvent.click(screen.getByRole("button", { name: "Más tarde" }));
    expect(screen.queryByRole("status")).toBeNull();
    view.rerender(tray({ ...info, latest: "0.65.0" }));
    expect(screen.getByText("v0.63.0 → v0.65.0")).toBeTruthy();
  });

  it("keeps dismissal across remounts without changing availability", () => {
    const view = render(tray());
    fireEvent.click(screen.getByRole("button", { name: "Más tarde" }));
    expect(screen.queryByRole("status")).toBeNull();
    view.unmount();
    const reopened = render(tray());
    expect(reopened.container.innerHTML).toBe("");
    expect(info.has_update).toBe(true);
  });

  it("renders in the panel flow instead of floating or sticking over content", () => {
    render(tray());
    const card = screen.getByRole("status");
    expect(["", "static", "relative"]).toContain(card.style.position);
    expect(card.style.bottom).toBe("");
    expect(card.style.zIndex).toBe("");
  });

  it("uses theme-independent focusable actions instead of DialogButton classes", () => {
    const { container } = render(tray());
    for (const name of ["Actualizar", "Más tarde"]) {
      expect(screen.getByRole("button", { name }).className).not.toContain("DialogButton");
    }
    expect(container.querySelector(".DialogButton")).toBeNull();
  });

  it("persists the dismissed version durably and stays hidden after a reload", () => {
    const view = render(tray());
    fireEvent.click(screen.getByRole("button", { name: "Más tarde" }));
    expect(window.localStorage.getItem("pdc:updateDismissedVersion")).toBe("0.64.0");
    expect(setUiPrefs).toHaveBeenCalledWith({ "pdc:updateDismissedVersion": "0.64.0" });
    view.unmount();
    vi.resetModules();
    return import("./UpdateNotice").then(({ UpdateNotice: Reloaded }) => {
      const { container } = render(<Reloaded lang="es" info={info} status="idle" />);
      expect(container.innerHTML).toBe("");
    });
  });
});
