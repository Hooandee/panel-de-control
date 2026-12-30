// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { cloneElement, createElement, useState, type ReactElement, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  modal: null as ReactNode | null,
  submitReport: vi.fn(async () => ({ ok: true, code: "PDC-TEST" })),
  steamDiagnostics: vi.fn(),
  upscalersContext: vi.fn(() => ({ status: "available", running: { live_appid: "123", stable_appid: "123", name: "Game" } })),
  steamOverlay: {
    snapshot_status: "available",
    resolver: "global",
    settings_available: true,
    read_available: true,
    write_available: true,
    raw_level: 0,
    ui_level: 0,
    master_enabled: false,
    service_state: 2,
    show_over_steam: false,
    last_activation: {
      outcome: "not_attempted",
      before_level: null,
      requested_level: null,
      observed_level: null,
    },
    last_deactivation: {
      outcome: "not_attempted",
      before_level: null,
      observed_level: null,
    },
  },
}));

vi.mock("@decky/ui", () => ({
  DialogButton: ({ children, ...props }: { children?: ReactNode }) => (
    <button type="button" {...props}>{children}</button>
  ),
  Focusable: ({
    children,
    onActivate,
    onClick,
    onGamepadFocus: _onGamepadFocus,
    onGamepadBlur: _onGamepadBlur,
    preferredFocus: _preferredFocus,
    noFocusRing: _noFocusRing,
    ...props
  }: {
    children?: ReactNode;
    onActivate?: () => void;
    onClick?: () => void;
    onGamepadFocus?: () => void;
    onGamepadBlur?: () => void;
    preferredFocus?: boolean;
    noFocusRing?: boolean;
    [key: string]: unknown;
  }) => createElement(
    onActivate || onClick ? "button" : "div",
    {
      ...props,
      ...(onActivate || onClick ? { type: "button" } : {}),
      onClick: onClick ?? onActivate,
    },
    children,
  ),
  ModalRoot: ({ children, closeModal, onOK, bOKDisabled }: {
    children?: ReactNode;
    closeModal?: () => void;
    onOK?: () => void;
    bOKDisabled?: boolean;
  }) => (
    <form onSubmit={async (event) => {
      event.preventDefault();
      if (bOKDisabled) return;
      if (onOK) await onOK();
      closeModal?.();
    }}>
      {children}
    </form>
  ),
  showModal: (node: ReactNode) => { mocks.modal = node; },
  TextField: ({ value, onChange, onFocus, onBlur }: {
    value: string;
    onChange: (event: unknown) => void;
    onFocus?: () => void;
    onBlur?: () => void;
  }) => (
    <input value={value} onChange={onChange} onFocus={onFocus} onBlur={onBlur} />
  ),
}));

vi.mock("../i18n", () => ({
  useI18n: () => ({ t: (key: string) => key }),
}));

vi.mock("../api", () => ({
  getDevice: vi.fn(() => new Promise(() => {})),
  submitReport: mocks.submitReport,
}));

vi.mock("../report/upscalersContext", () => ({ upscalersReportContext: mocks.upscalersContext }));
vi.mock("../launch/reportContext", () => ({ launchReportContext: vi.fn(async () => ({})) }));
vi.mock("../mangohud/steamOverlay", () => ({
  steamOverlay: { diagnostics: mocks.steamDiagnostics },
}));
vi.mock("../deckyInternal", () => ({ quickAccessTabDiagnostics: vi.fn(() => ({})) }));
vi.mock("../qamDocument", () => ({ getQamDocument: vi.fn(() => document) }));
vi.mock("./FocusRoot", () => ({ FocusRoot: ({ children }: { children: ReactNode }) => <>{children}</> }));

import { openReportModal } from "./ReportModal";
import { setUiEventSink } from "../system/uiEvents";

describe("ReportModal request type", () => {
  it("keeps the draft after keyboard confirmation and sends only from the send button", async () => {
    const events: unknown[][] = [];
    setUiEventSink((...args) => events.push(args));
    openReportModal();
    const Report = () => {
      const [closed, setClosed] = useState(false);
      return closed
        ? <div>Report closed</div>
        : cloneElement(mocks.modal as ReactElement<{ closeModal: () => void }>, {
          closeModal: () => setClosed(true),
        });
    };
    render(<Report />);
    fireEvent.click(screen.getByRole("radio", { name: "report.kind.bug" }));
    fireEvent.click(screen.getByRole("button", { name: "report.cat.ui" }));
    const text = "Al escribir un reporte con teclado virtual, se cancela el reporte al pulsar intro";
    fireEvent.focus(screen.getByRole("textbox"));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: text } });

    await act(async () => {
      fireEvent.submit(screen.getByRole("textbox").closest("form")!);
    });

    await waitFor(() => expect(screen.getByRole("textbox")).toHaveProperty("value", text));
    expect(mocks.submitReport).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "report.send" }));
    await waitFor(() => expect(mocks.submitReport).toHaveBeenCalledWith(
      ["ui"], text, expect.objectContaining({
        report_kind: "bug",
        report_ui: expect.objectContaining({ surface: "steam_qam", width: window.innerWidth }),
      }),
    ));
    fireEvent.click(await screen.findByRole("button", { name: "report.close" }));
    expect(screen.getByText("Report closed")).toBeTruthy();
    setUiEventSink(null);
    expect(events).toContainEqual(["report", "confirm", "{}", true]);
    expect(events).toContainEqual(["report", "close", "{}", true]);
    expect(events).toContainEqual(["report", "text_focus", '{"surface":"steam_qam"}', true]);
    expect(events).toContainEqual(["report", "category", '{"surface":"steam_qam","category":"ui","selected":true}', true]);
    expect(JSON.stringify(events)).not.toContain(text);
  });

  it("records the form surface without the user's description", async () => {
    const events: unknown[][] = [];
    setUiEventSink((...args) => events.push(args));
    openReportModal();
    render(mocks.modal);
    fireEvent.click(screen.getByRole("radio", { name: "report.kind.feature" }));
    fireEvent.click(screen.getByRole("button", { name: "report.cat.ui" }));
    const description = "private description that must not enter UI diagnostics";
    fireEvent.focus(screen.getByRole("textbox"));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: description } });
    fireEvent.blur(screen.getByRole("textbox"));
    fireEvent.click(screen.getByRole("button", { name: "report.send" }));
    await waitFor(() => expect(mocks.submitReport).toHaveBeenCalledWith(
      ["ui"], description, expect.objectContaining({ report_ui: expect.objectContaining({ surface: "steam_qam", width: window.innerWidth }) }),
    ));
    setUiEventSink(null);
    expect(JSON.stringify(events)).not.toContain(description);
    expect(events).toContainEqual(["report", "text_blur", '{"surface":"steam_qam"}', true]);
  });

  it("submits Escaladores with its separate running-game context", async () => {
    openReportModal();
    render(mocks.modal);
    fireEvent.click(screen.getByRole("radio", { name: "report.kind.bug" }));
    fireEvent.click(screen.getByRole("button", { name: "report.cat.upscalers" }));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "FSR does not activate" } });
    fireEvent.click(screen.getByRole("button", { name: "report.send" }));
    await waitFor(() => expect(mocks.submitReport).toHaveBeenCalledWith(
      ["upscalers"], "FSR does not activate", expect.objectContaining({
        upscalers: { status: "available", running: { live_appid: "123", stable_appid: "123", name: "Game" } },
      }),
    ));
  });

  beforeEach(() => {
    mocks.steamDiagnostics.mockReturnValue(mocks.steamOverlay);
  });

  afterEach(() => {
    cleanup();
    setUiEventSink(null);
    mocks.modal = null;
    mocks.submitReport.mockClear();
    mocks.steamDiagnostics.mockReset();
  });

  it("requires an explicit report type before revealing the form", () => {
    openReportModal();
    render(mocks.modal);

    const problem = screen.getByRole("radio", { name: "report.kind.bug" });
    const feature = screen.getByRole("radio", { name: "report.kind.feature" });
    expect(problem.getAttribute("aria-checked")).toBe("false");
    expect(feature.getAttribute("aria-checked")).toBe("false");
    expect(screen.getByRole("radiogroup").getAttribute("flow-children")).toBe("row");
    expect(screen.queryByRole("button", { name: "report.cat.themes" })).toBeNull();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("button", { name: "report.send" })).toBeNull();
  });

  it("preserves the area and text when changing type and submits a feature request", async () => {
    openReportModal();
    render(mocks.modal);

    fireEvent.click(screen.getByRole("radio", { name: "report.kind.bug" }));

    fireEvent.click(screen.getByRole("button", { name: "report.cat.themes" }));
    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "Add automatic theme rotation" },
    });
    fireEvent.click(screen.getByRole("button", { name: "report.kind.change" }));
    fireEvent.click(screen.getByRole("radio", { name: "report.kind.feature" }));

    expect(screen.getByText("report.intro.feature")).toBeTruthy();
    expect(screen.getByRole("textbox")).toHaveProperty(
      "value",
      "Add automatic theme rotation",
    );

    fireEvent.click(screen.getByRole("button", { name: "report.send" }));

    await waitFor(() => expect(mocks.submitReport).toHaveBeenCalledWith(
      ["themes"],
      "Add automatic theme rotation",
      expect.objectContaining({ report_kind: "feature" }),
    ));
    expect(await screen.findByText("report.done.thanks.feature")).toBeTruthy();
    expect(screen.getByText("report.code.hint.feature")).toBeTruthy();
    expect(mocks.steamDiagnostics).not.toHaveBeenCalled();
  });

  it("restores focus to the selected request type when reopening the selector", () => {
    openReportModal();
    render(mocks.modal);

    fireEvent.click(screen.getByRole("radio", { name: "report.kind.feature" }));
    fireEvent.click(screen.getByRole("button", { name: "report.kind.change" }));

    expect(document.activeElement).toBe(
      screen.getByRole("radio", { name: "report.kind.feature" }),
    );
  });

  it("keeps the change-type action compact beside the selected type", () => {
    openReportModal();
    render(mocks.modal);

    fireEvent.click(screen.getByRole("radio", { name: "report.kind.feature" }));

    const change = screen.getByRole("button", { name: "report.kind.change" });
    expect(change.style.width).toBe("112px");
    expect(change.style.flex).toBe("0 0 auto");
  });

  it("includes the current Steam overlay state in a HUD report", async () => {
    openReportModal();
    render(mocks.modal);

    fireEvent.click(screen.getByRole("radio", { name: "report.kind.bug" }));
    fireEvent.click(screen.getByRole("button", { name: "report.cat.hud" }));
    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "No aparece el HUD" },
    });
    fireEvent.click(screen.getByRole("button", { name: "report.send" }));

    await waitFor(() => expect(mocks.submitReport).toHaveBeenCalledWith(
      ["hud"],
      "No aparece el HUD",
      expect.objectContaining({
        hud: { steam_overlay: mocks.steamOverlay, v2: { runtime: false } },
      }),
    ));
  });

  it("offers AutoTDP separately from manual TDP and submits that category", async () => {
    openReportModal();
    render(mocks.modal);

    fireEvent.click(screen.getByRole("radio", { name: "report.kind.bug" }));
    expect(screen.getByRole("button", { name: "report.cat.tdp" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "report.cat.auto_tdp" }));
    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "Los FPS caen y tarda en recuperar" },
    });
    fireEvent.click(screen.getByRole("button", { name: "report.send" }));

    await waitFor(() => expect(mocks.submitReport).toHaveBeenCalledWith(
      ["auto_tdp"],
      "Los FPS caen y tarda en recuperar",
      expect.objectContaining({ report_kind: "bug" }),
    ));
  });
  it("submits the selected Ambiente category without requiring Other", async () => {
    openReportModal();
    render(mocks.modal);
    fireEvent.click(screen.getByRole("radio", { name: "report.kind.bug" }));
    fireEvent.click(screen.getByRole("button", { name: "report.cat.ambient" }));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "El fondo no aparece" } });
    fireEvent.click(screen.getByRole("button", { name: "report.send" }));
    await waitFor(() => expect(mocks.submitReport).toHaveBeenCalledWith(
      ["ambient"], "El fondo no aparece", expect.objectContaining({ report_kind: "bug" }),
    ));
  });

});
