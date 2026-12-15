// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { EInkDesign, EInkPrefs } from "../../api";

const api = vi.hoisted(() => ({ save: vi.fn(async () => ({ ok: true, id: "a1b2c3d4" })), prefs: vi.fn(async () => ({ ok: true })) }));

vi.mock("@decky/ui", () => ({
  DialogButton: ({ children, onClick, style, "aria-label": label, "aria-disabled": off }: any) =>
    <button style={style} aria-label={label} aria-disabled={off} onClick={onClick}>{children}</button>,
  Focusable: ({ children, onClick, style, "aria-label": label }: any) => <div style={style} aria-label={label} onClick={onClick}>{children}</div>,
  TextField: ({ value, onChange }: any) => <input value={value} onChange={onChange} />,
  GamepadButton: { DIR_LEFT: 11, DIR_RIGHT: 12, DIR_UP: 9, DIR_DOWN: 10, BUMPER_LEFT: 5, BUMPER_RIGHT: 6 },
  NavEntryPositionPreferences: { MAINTAIN_X: 2 },
}));
vi.mock("../../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
vi.mock("./InkPreview", () => ({ InkPreview: () => <div data-testid="stage" /> }));
vi.mock("./engine", () => ({
  renderScreen: vi.fn(async () => ({ bits: new Uint8Array(0), frame: new Uint8Array(0), complete: true })),
  repaintEInk: vi.fn(),
  showOnPanel: vi.fn(async () => "queued"),
}));
vi.mock("../../api", () => ({ saveEInkDesign: api.save, setEInkPrefs: api.prefs }));

import { EditorContext } from "../../components/editor";
import { DesignBody } from "./DesignEditor";

const prefs = { design: null, city: null } as unknown as EInkPrefs;
const design: EInkDesign = { id: "", name: "", blocks: [] };

const addPiece = (category: string, piece: string) => {
  fireEvent.click(screen.getByLabelText("eink.design.tab.pieces"));
  fireEvent.click(screen.getByLabelText(`eink.design.cat.${category}`));
  fireEvent.click(screen.getByLabelText(`eink.design.block.${piece}`));
};

afterEach(cleanup);

describe("the design editor", () => {
  it("adds a piece from the box and saves the design it has built", async () => {
    const onSaved = vi.fn();
    vi.useFakeTimers();
    render(<DesignBody initial={design} prefs={prefs} onSaved={onSaved} />);
    fireEvent.click(screen.getByLabelText("eink.design.cat.time"));
    fireEvent.click(screen.getByLabelText("eink.design.block.clock"));
    fireEvent.click(screen.getByLabelText("eink.design.save"));
    await act(async () => { await vi.advanceTimersByTimeAsync(400); });
    expect(api.save).toHaveBeenCalled();
    const [saved] = api.save.mock.calls[0] as unknown as [EInkDesign];
    expect(saved.blocks).toHaveLength(1);
    expect(saved.blocks[0]).toMatchObject({ type: "clock", x: 0, y: 0 });
    expect(onSaved).toHaveBeenCalledWith("a1b2c3d4");
    vi.useRealTimers();
  });

  it("keeps a piece chosen after undoing the one that was being edited", () => {
    render(<DesignBody initial={design} prefs={prefs} onSaved={() => undefined} />);
    addPiece("time", "clock");
    addPiece("shape", "line");
    expect(screen.getByText("eink.design.pieceOf")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("eink.design.undo"));
    // The piece that is gone cannot stay chosen: the inspector would be a row of dead buttons.
    expect(screen.getByLabelText("eink.design.remove")).toBeTruthy();
    expect(screen.queryByText("eink.design.empty")).toBeNull();
    fireEvent.click(screen.getByLabelText("eink.design.undo"));
    expect(screen.getAllByText("eink.design.empty").length).toBeGreaterThan(0);
    expect(screen.queryByText("eink.design.pieceOf")).toBeNull();
  });

  it("undoes a piece removed with the pointer, which never finished its move", () => {
    render(<DesignBody initial={design} prefs={prefs} onSaved={() => undefined} />);
    addPiece("time", "clock");
    addPiece("shape", "line");
    fireEvent.click(screen.getByLabelText("eink.design.remove"));
    expect(screen.getByText("eink.design.pieceOf")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("eink.design.undo"));
    expect(screen.getAllByLabelText("eink.design.remove").length).toBeGreaterThan(0);
    expect(screen.getByText("eink.design.pieceOf")).toBeTruthy();
  });

  it("leaves a panel that chooses for itself choosing", async () => {
    render(<DesignBody initial={design} prefs={{ ...prefs, mode: "auto" } as EInkPrefs} onSaved={() => undefined} />);
    addPiece("time", "clock");
    await act(async () => { fireEvent.click(screen.getByText("eink.ui.show")); });
    expect(api.prefs).toHaveBeenCalledWith({ design: "a1b2c3d4" });
    expect(api.prefs, "the rotation is not pinned to the design").not.toHaveBeenCalledWith(expect.objectContaining({ mode: "composer" }));
  });

  it("pins the panel to the design when it was already pinned to a page", async () => {
    render(<DesignBody initial={design} prefs={{ ...prefs, mode: "clock" } as unknown as EInkPrefs} onSaved={() => undefined} />);
    addPiece("time", "clock");
    await act(async () => { fireEvent.click(screen.getByText("eink.ui.show")); });
    expect(api.prefs).toHaveBeenCalledWith({ mode: "composer", design: "a1b2c3d4" });
  });

  it("stays open when the faceplate cannot be set, and sends again when asked", async () => {
    const close = vi.fn();
    api.prefs.mockResolvedValueOnce({ ok: false, error: "nope" } as never);
    render(
      <EditorContext.Provider value={{ close, leave: () => undefined, markDirty: () => undefined }}>
        <DesignBody initial={design} prefs={prefs} onSaved={() => undefined} />
      </EditorContext.Provider>,
    );
    addPiece("time", "clock");
    await act(async () => { fireEvent.click(screen.getByText("eink.ui.show")); });
    expect(close).not.toHaveBeenCalled();
    expect(screen.getByText("eink.design.showFailed")).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByText("eink.ui.show")); });
    expect(close).toHaveBeenCalled();
  });
});
