// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { EditorContext } from "./EditorContext";
import { DestructiveSheet } from "./confirmDestructive";
import { Sheet } from "./Sheet";

vi.mock("@decky/ui", () => ({
  Focusable: ({ children, style, onActivate, onClick }: any) => <div style={style} onClick={onClick ?? onActivate}>{children}</div>,
  DialogButton: ({ children, onClick, "aria-label": label }: any) => <button aria-label={label} onClick={onClick}>{children}</button>,
  ModalRoot: ({ children }: any) => <div>{children}</div>,
  showModal: () => ({ Close: () => undefined }),
}));
vi.mock("@decky/api", () => ({ callable: () => () => Promise.resolve() }));
vi.mock("../../navigation/showModal", () => ({ showModal: () => ({ Close: () => undefined }) }));

afterEach(() => { cleanup(); vi.useRealTimers(); });

function host() {
  const guards: (() => void)[] = [];
  const pushBackGuard = vi.fn((guard: () => void) => { guards.push(guard); return () => { guards.splice(guards.indexOf(guard), 1); }; });
  return { guards, pushBackGuard, wrap: (node: React.ReactNode) => <EditorContext.Provider value={{ close: vi.fn(), leave: vi.fn(), markDirty: vi.fn(), pushBackGuard }}>{node}</EditorContext.Provider> };
}

describe("Sheet", () => {
  it("moves the focus into itself, and B (its guard) closes it without leaving the editor", () => {
    vi.useFakeTimers();
    const { guards, wrap } = host();
    const onClose = vi.fn();
    render(wrap(<Sheet title="Pegar" onClose={onClose}><input aria-label="campo" /><button>ok</button></Sheet>));
    act(() => { vi.advanceTimersByTime(60); });
    expect(document.activeElement).toBe(screen.getByLabelText("campo"));
    expect(guards).toHaveLength(1);
    guards[0]();
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("releases its guard when it goes away", () => {
    const { guards, wrap } = host();
    const view = render(wrap(<Sheet title="t" onClose={() => undefined}><button>ok</button></Sheet>));
    expect(guards).toHaveLength(1);
    view.unmount();
    expect(guards).toHaveLength(0);
  });
});

describe("DestructiveSheet", () => {
  it("cancels with the safe button or B, and only confirms with the destructive one", () => {
    const { guards, wrap } = host();
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(wrap(<DestructiveSheet title="¿Descartar?" desc="d" confirmLabel="Descartar" cancelLabel="Seguir" onConfirm={onConfirm} onCancel={onCancel} />));
    fireEvent.click(screen.getByLabelText("Seguir"));
    expect(onCancel).toHaveBeenCalledTimes(1);
    guards[0]();
    expect(onCancel).toHaveBeenCalledTimes(2);
    expect(onConfirm).not.toHaveBeenCalled();
    fireEvent.click(screen.getByLabelText("Descartar"));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });
});
