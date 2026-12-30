// @vitest-environment happy-dom
import { HTMLAttributes, ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";

vi.mock("@decky/ui", () => ({
  Focusable: ({
    children,
    noFocusRing: _noFocusRing,
    onActivate,
    onClick,
    ...props
  }: {
    children?: ReactNode;
    noFocusRing?: boolean;
    onActivate?: () => void;
  } & HTMLAttributes<HTMLDivElement>) => (
    <div {...props} onClick={onClick ?? onActivate}>{children}</div>
  ),
}));
vi.mock("../i18n", () => ({
  useI18n: () => ({
    t: (key: string) => `copy:${key}`,
  }),
}));

import { TdpConflictCard } from "./TdpConflictCard";

const noop = () => {};
const legacyDescription = "copy:tdp.conflict.card.desc";
const powerstationDescription = "copy:tdp.conflict.card.desc.powerstation";

describe("TdpConflictCard conflict explanation", () => {
  afterEach(cleanup);

  it.each([
    {
      rival: "SimpleDeckyTDP",
      rivals: { plugins: ["SimpleDeckyTDP"], hhd: false, powerstation: false },
    },
    {
      rival: "HHD",
      rivals: { plugins: [], hhd: true, powerstation: false },
    },
  ])("preserves the existing takeover explanation for $rival", ({ rivals }) => {
    render(
      <TdpConflictCard
        rivals={rivals}
        onDisableRival={noop}
        onTakeHhd={noop}
        onDisablePdcTdp={noop}
      />,
    );

    expect(screen.getByText(legacyDescription)).toBeTruthy();
    expect(screen.queryByText(powerstationDescription)).toBeNull();
  });

  it("uses the neutral explanation when PowerStation is active", () => {
    render(
      <TdpConflictCard
        rivals={{ plugins: [], hhd: false, powerstation: true }}
        onDisableRival={noop}
        onTakeHhd={noop}
        onDisablePdcTdp={noop}
      />,
    );

    expect(screen.getByText(powerstationDescription)).toBeTruthy();
    expect(screen.queryByText(legacyDescription)).toBeNull();
    expect(
      screen.getByText("copy:tdp.conflict.powerstation.disablePdc"),
    ).toBeTruthy();
  });

  it("keeps the neutral explanation when PowerStation coexists with another rival", () => {
    render(
      <TdpConflictCard
        rivals={{ plugins: ["SimpleDeckyTDP"], hhd: true, powerstation: true }}
        onDisableRival={noop}
        onTakeHhd={noop}
        onDisablePdcTdp={noop}
      />,
    );

    expect(screen.getByText(powerstationDescription)).toBeTruthy();
    expect(screen.queryByText(legacyDescription)).toBeNull();
  });

  it("releases Panel de Control through the existing action without taking over SteamOS Manager", () => {
    const release = vi.fn();
    const takeover = vi.fn();
    render(<TdpConflictCard rivals={{ plugins: [], hhd: false, powerstation: false, steamOsManager: true }} onDisableRival={takeover} onTakeHhd={takeover} onDisablePdcTdp={release} />);
    expect(screen.getByText("copy:tdp.conflict.steamos.desc")).toBeTruthy();
    expect(screen.queryByText(legacyDescription)).toBeNull();
    fireEvent.click(screen.getByText("copy:tdp.conflict.steamos.release"));
    expect(release).toHaveBeenCalledTimes(1);
    expect(takeover).not.toHaveBeenCalled();
  });

  it("offers to hide the SteamOS Manager card for good only when asked to", () => {
    const hide = vi.fn();
    const rivals = { plugins: [], hhd: false, powerstation: false, steamOsManager: true };
    const { rerender } = render(<TdpConflictCard rivals={rivals} onDisableRival={noop} onTakeHhd={noop} onDisablePdcTdp={noop} />);
    expect(screen.queryByText("copy:tdp.control.panel")).toBeNull();
    rerender(<TdpConflictCard rivals={rivals} onDisableRival={noop} onTakeHhd={noop} onDisablePdcTdp={noop} onHide={hide} />);
    fireEvent.click(screen.getByText("copy:tdp.control.panel"));
    expect(hide).toHaveBeenCalledTimes(1);
  });

  it("stacks the takeover action below its copy and lets long labels wrap", () => {
    render(
      <TdpConflictCard
        rivals={{ plugins: [], hhd: true, powerstation: false }}
        onDisableRival={noop}
        onTakeHhd={noop}
        onDisablePdcTdp={noop}
      />,
    );

    const action = screen.getByText("copy:tdp.control.panel");
    const row = action.parentElement!;

    expect(row.style.flexDirection).toBe("column");
    expect(row.style.alignItems).toBe("stretch");
    expect(action.style.width).toBe("100%");
    expect(action.style.whiteSpace).toBe("normal");
  });
});
