// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@decky/ui", () => ({
  DialogButton: ({ children, onClick, style, "aria-label": label, "aria-disabled": ad }: any) => <button style={style} aria-label={label} aria-disabled={ad} onClick={onClick}>{children}</button>,
  Focusable: ({ children, onClick, onActivate, style, "aria-label": label }: any) => <div style={style} aria-label={label} onClick={onClick ?? onActivate}>{children}</div>,
  TextField: ({ value, onChange }: any) => <input value={value} onChange={onChange} />,
  GamepadButton: { DIR_LEFT: 11, DIR_RIGHT: 12, DIR_UP: 9, DIR_DOWN: 10, BUMPER_LEFT: 5, BUMPER_RIGHT: 6, TRIGGER_LEFT: 7 },
  NavEntryPositionPreferences: { MAINTAIN_X: 2 },
}));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string, p?: { n: number; total: number }) => (p ? `${key} ${p.n}/${p.total}` : key) }) }));
vi.mock("../api", () => ({ saveAccessoryDrawing: vi.fn() }));

import { DrawBody } from "./DrawEditor";

afterEach(cleanup);

describe("draw editor history", () => {
  it("undoes an added frame", () => {
    render(<DrawBody initial={{ name: "", frames: [], fps: 8 }} onSent={vi.fn()} />);
    expect(screen.getByText("accessories.draw.frame.of 1/1")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("accessories.draw.frame.add"));
    expect(screen.getByText("accessories.draw.frame.of 2/2")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("accessories.draw.undo"));
    expect(screen.getByText("accessories.draw.frame.of 1/1")).toBeTruthy();
  });

  it("keeps the undo button dimmed until there is something to undo", () => {
    render(<DrawBody initial={{ name: "", frames: [], fps: 8 }} onSent={vi.fn()} />);
    expect(screen.getByLabelText("accessories.draw.undo").getAttribute("aria-disabled")).toBe("true");
    fireEvent.click(screen.getByLabelText("accessories.draw.frame.copy"));
    expect(screen.getByLabelText("accessories.draw.undo").getAttribute("aria-disabled")).toBe("false");
  });
});
