// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@decky/ui", async () => {
  const { createRoot } = await vi.importActual<typeof import("react-dom/client")>("react-dom/client");
  const { flushSync } = await vi.importActual<typeof import("react-dom")>("react-dom");
  const text = (node: any): string => (typeof node === "string" ? node : Array.isArray(node) ? node.map(text).join("") : node?.props ? text(node.props.children) : "");
  return {
  showContextMenu: (menu: any) => {
    const host = document.body.appendChild(document.createElement("div"));
    const root = createRoot(host);
    flushSync(() => root.render(menu));
    return { Hide: () => { root.unmount(); host.remove(); } };
  },
  Menu: ({ children }: any) => <div role="menu">{children}</div>,
  MenuItem: ({ children, onSelected, disabled }: any) => <button aria-label={text(children)} aria-disabled={disabled} onClick={onSelected}>{children}</button>,
  DialogButton: ({ children, onClick, style, "aria-label": label, "aria-disabled": ad, "aria-pressed": ap }: any) => (
    <button style={style} aria-label={label} aria-disabled={ad} aria-pressed={ap} onClick={onClick}>{children}</button>
  ),
  // Escape stands for the B button.
  Focusable: ({ children, onClick, onActivate, onKeyDown, onCancelButton, style, ...rest }: any) => (
    <div style={style} onClick={onClick ?? onActivate} tabIndex={0} {...rest}
      onKeyDown={(event: any) => { if (event.key === "Escape" && onCancelButton) onCancelButton(event); onKeyDown?.(event); }}>{children}</div>
  ),
  NavEntryPositionPreferences: { MAINTAIN_X: 2 },
  };
});

import { MenuRow } from "./MenuRow";
import { Collapsible } from "./parts";
import { Segmented } from "./Segmented";
import { Stepper, stepValue } from "./Stepper";
import { Swatches } from "./Swatches";

afterEach(cleanup);

describe("Stepper", () => {
  const props = { decrementLabel: "less", incrementLabel: "more", min: 0, max: 2, step: 0.5 };

  it("steps with the buttons and shows the value", () => {
    const onChange = vi.fn();
    render(<Stepper {...props} value={1} onChange={onChange} format={(v) => `${v}x`} />);
    expect(screen.getByRole("spinbutton").textContent).toBe("1x");
    fireEvent.click(screen.getByLabelText("more"));
    expect(onChange).toHaveBeenLastCalledWith(1.5);
    fireEvent.click(screen.getByLabelText("less"));
    expect(onChange).toHaveBeenLastCalledWith(0.5);
  });

  it("steps with the arrow keys", () => {
    const onChange = vi.fn();
    const { container } = render(<Stepper {...props} value={1} onChange={onChange} />);
    fireEvent.keyDown(container.firstElementChild!, { key: "ArrowRight" });
    expect(onChange).toHaveBeenLastCalledWith(1.5);
    fireEvent.keyDown(container.firstElementChild!, { key: "ArrowLeft" });
    expect(onChange).toHaveBeenLastCalledWith(0.5);
  });

  it("does not go past the limits and dims the button without disabling it", () => {
    const onChange = vi.fn();
    render(<Stepper {...props} value={2} onChange={onChange} />);
    const more = screen.getByLabelText("more");
    expect(more.getAttribute("aria-disabled")).toBe("true");
    expect((more as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(more);
    expect(onChange).not.toHaveBeenCalled();
  });

  it("clamps and avoids float drift", () => {
    expect(stepValue(0.1, 2, { min: 0, max: 1, step: 0.1 })).toBe(0.3);
    expect(stepValue(0.9, 5, { min: 0, max: 1, step: 0.1 })).toBe(1);
    expect(stepValue(0, -1, { min: 0, max: 1, step: 0.1 })).toBe(0);
  });
});

describe("Segmented", () => {
  const options = [{ value: "a", label: "A" }, { value: "b", label: "B" }, { value: "c", label: "C" }] as const;

  it("marks the selected option and reports a pick", () => {
    const onChange = vi.fn();
    render(<Segmented options={[...options]} value="b" onChange={onChange} />);
    expect(screen.getByText("B").getAttribute("aria-checked")).toBe("true");
    expect(screen.getByText("A").getAttribute("aria-checked")).toBe("false");
    fireEvent.click(screen.getByText("C"));
    expect(onChange).toHaveBeenCalledWith("c");
  });

  it("ignores picks while disabled", () => {
    const onChange = vi.fn();
    render(<Segmented options={[...options]} value="a" onChange={onChange} disabled />);
    fireEvent.click(screen.getByText("B"));
    expect(onChange).not.toHaveBeenCalled();
  });
});

describe("Swatches", () => {
  const options = [
    { id: "r", color: "red", label: "Red" }, { id: "g", color: "green", label: "Green" }, { id: "b", color: "blue", label: "Blue" },
  ];

  it("selects a colour and marks the current one", () => {
    const onChange = vi.fn();
    render(<Swatches options={options} value="g" onChange={onChange} columns={2} />);
    expect(screen.getByLabelText("Green").getAttribute("aria-checked")).toBe("true");
    fireEvent.click(screen.getByLabelText("Blue"));
    expect(onChange).toHaveBeenCalledWith("b");
  });

  it("keeps a short last row to the width of a full one when aligned", () => {
    const { container } = render(<Swatches options={options} value={null} onChange={vi.fn()} columns={4} align />);
    expect(container.querySelectorAll("[aria-hidden]")).toHaveLength(1);
  });

  it("appends a custom entry that opens the picker", () => {
    const onPick = vi.fn();
    render(<Swatches options={options} value={null} onChange={vi.fn()} custom={{ label: "Custom", onPick }} />);
    fireEvent.click(screen.getByLabelText("Custom"));
    expect(onPick).toHaveBeenCalled();
  });

  it("opens its choices in Steam's menu, with their previews, and closes on a pick", () => {
    const onPick = vi.fn();
    render(<MenuRow label="Font" value="a" onPick={onPick} options={[{ value: "a", label: "Alpha" }, { value: "b", label: "Beta", preview: <i data-testid="beta-preview" /> }]} />);
    expect(screen.queryByLabelText("Beta")).toBeNull();
    fireEvent.click(screen.getByLabelText("Font: Alpha"));
    expect(screen.getByTestId("beta-preview")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Beta"));
    expect(onPick).toHaveBeenCalledWith("b");
    expect(screen.queryByLabelText("Beta")).toBeNull();
  });

  it("shows a disabled choice that cannot be picked", () => {
    const onPick = vi.fn();
    render(<MenuRow label="Metric" value="a" onPick={onPick} options={[{ value: "a", label: "Alpha" }, { value: "b", label: "Beta", disabled: true }]} />);
    fireEvent.click(screen.getByLabelText("Metric: Alpha"));
    fireEvent.click(screen.getByLabelText("Beta"));
    expect(onPick).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Beta").getAttribute("aria-disabled")).toBe("true");
  });
});

describe("Collapsible", () => {
  it("folds on B from inside without passing B on to the editor", () => {
    const leave = vi.fn();
    render(<div onKeyDown={leave}><Collapsible label="Advanced"><button aria-label="inner" /></Collapsible></div>);
    fireEvent.click(screen.getByLabelText("Advanced"));
    fireEvent.keyDown(screen.getByLabelText("inner"), { key: "Escape" });
    expect(screen.queryByLabelText("inner")).toBeNull();
    expect(leave).not.toHaveBeenCalled();
  });
});
