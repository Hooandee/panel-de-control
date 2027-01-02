// @vitest-environment happy-dom
import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));

import { LaunchPreview } from "./LaunchPreview";

it("shows a quoted value as one piece of what the editor adds", () => {
  const added = 'WINEDLLOVERRIDES="dxgi=n, b"';
  render(<LaunchPreview preview={`${added} mangohud %command%`} owned={new Set([added])} />);
  const color = (text: string) => screen.getByText(text).style.color;
  expect(color(added)).not.toBe(color("mangohud"));
});
