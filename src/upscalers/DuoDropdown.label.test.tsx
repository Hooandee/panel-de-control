// @vitest-environment happy-dom
import { cleanup, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, expect, it, vi } from "vitest";
vi.mock("../themes/runtime/navigationAccess", () => ({ createThemeNavigationAccess: () => ({ focus: () => true }) }));
vi.mock("./pageMemory", () => ({ holdPage: vi.fn() }));
// Steam's Dropdown reads the selected option's label once, when it mounts.
vi.mock("@decky/ui", () => ({
  Dropdown: (props: any) => {
    const [shown] = useState(() => props.rgOptions.find((option: any) => option.data === props.selectedOption)?.label);
    return <button>{props.renderButtonValue(shown)}</button>;
  },
}));
import { DuoDropdown } from "./DuoDropdown";
afterEach(cleanup);
const base = { controlId: "game:1:fg", label: "Frame generation", onChange: () => {} };
it("shows the new label when only the selected option's text changes", () => {
  const view = render(<DuoDropdown {...base} value="mako5" options={[{ value: "off", label: "Off" }, { value: "mako5", label: <span><i />Mako 5.0</span> }]} />);
  expect(screen.getByRole("button").textContent).toContain("Mako 5.0");
  view.rerender(<DuoDropdown {...base} value="mako5" options={[{ value: "off", label: "Off" }, { value: "mako5", label: <span><i />Mako 5.5</span> }]} />);
  expect(screen.getByRole("button").textContent).toContain("Mako 5.5");
});
