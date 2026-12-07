// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@decky/ui", () => ({
  DialogButton: ({ children, onClick, style, "aria-label": label, "aria-expanded": ae, "aria-disabled": ad }: any) => (
    <button style={style} aria-label={label} aria-expanded={ae} aria-disabled={ad} onClick={onClick}>{children}</button>
  ),
  Focusable: ({ children, onClick, onActivate, style, ...rest }: any) => <div style={style} onClick={onClick ?? onActivate} {...rest}>{children}</div>,
  NavEntryPositionPreferences: { MAINTAIN_X: 2 },
}));

import { hexToHsv, hsvToHex } from "./colorMath";
import { ColorPicker } from "./ColorPicker";
import { Collapsible, PadLegend } from "./parts";

afterEach(cleanup);

const labels = { hue: "Hue", saturation: "Saturation", brightness: "Brightness", less: "less", more: "more" };

describe("color math", () => {
  it("converts both ways without drift", () => {
    for (const hex of ["#ff0000", "#3df56b", "#3fd8f2", "#ffffff", "#000000", "#808080", "#9b4dff"]) {
      expect(hsvToHex(hexToHsv(hex))).toBe(hex);
    }
    expect(hexToHsv("#00ff00").h).toBe(120);
    expect(hexToHsv("nope")).toEqual({ h: 0, s: 0, v: 1 });
  });
});

describe("ColorPicker", () => {
  it("picks a hue and keeps saturation and brightness", () => {
    const onChange = vi.fn();
    render(<ColorPicker value="#3df56b" onChange={onChange} labels={labels} />);
    fireEvent.click(screen.getByLabelText("Hue 240"));
    const { h, s, v } = hexToHsv(onChange.mock.calls[0][0]);
    expect(Math.round(h)).toBe(240);
    expect(s).toBeCloseTo(hexToHsv("#3df56b").s, 1);
    expect(v).toBeCloseTo(hexToHsv("#3df56b").v, 1);
  });

  it("steps saturation and brightness and shows them as percent", () => {
    const onChange = vi.fn();
    render(<ColorPicker value="#ff0000" onChange={onChange} labels={labels} />);
    expect(screen.getByRole("spinbutton", { name: "Saturation" }).textContent).toBe("100 %");
    fireEvent.click(screen.getByLabelText("Saturation less"));
    expect(onChange).toHaveBeenLastCalledWith("#ff1919");
    fireEvent.click(screen.getByLabelText("Brightness less"));
    expect(hexToHsv(onChange.mock.calls[1][0]).v).toBeCloseTo(0.9, 1);
  });

  it("offers vivid hues to start from when the color is grey", () => {
    const onChange = vi.fn();
    render(<ColorPicker value="#808080" onChange={onChange} labels={labels} />);
    fireEvent.click(screen.getByLabelText("Hue 0"));
    expect(hexToHsv(onChange.mock.calls[0][0]).s).toBeCloseTo(0.85, 1);
  });
});

describe("Collapsible and PadLegend", () => {
  it("keeps its content out until opened", () => {
    render(<Collapsible label="Advanced"><span>inside</span></Collapsible>);
    expect(screen.queryByText("inside")).toBeNull();
    fireEvent.click(screen.getByLabelText("Advanced"));
    expect(screen.getByText("inside")).toBeTruthy();
    expect(screen.getByLabelText("Advanced").getAttribute("aria-expanded")).toBe("true");
  });

  it("draws the row variant with its summary and the same open state", () => {
    render(<Collapsible variant="row" label="What" summary="CPU"><span>inside</span></Collapsible>);
    expect(screen.getByText("CPU")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("What"));
    expect(screen.getByText("inside")).toBeTruthy();
  });

  it("lists each button with its action", () => {
    render(<PadLegend items={[{ glyph: "A", label: "grab" }, { glyph: "B", label: "back" }]} />);
    expect(screen.getByRole("note").textContent).toBe("AgrabBback");
  });
});
