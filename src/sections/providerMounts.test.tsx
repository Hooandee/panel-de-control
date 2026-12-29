// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { FC, ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const onScope = vi.hoisted(() => vi.fn());
const refresh = vi.hoisted(() => vi.fn());
const profileState = vi.hoisted(() => ({ scope: "global", owner: undefined as any, hasGameProfile: false, powerDisabled: false }));

vi.mock("@decky/api", () => ({ toaster: { toast: vi.fn() } }));
vi.mock("@decky/ui", () => ({
  Focusable: ({ children, ...props }: { children: ReactNode }) => <div {...props}>{children}</div>,
  PanelSectionRow: ({ children }: { children: ReactNode }) => <div>{children}</div>,
}));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
vi.mock("../tdp/useTdp", () => ({
  useTdp: () => ({
    tdp: { supported: false, has_game_profile: profileState.hasGameProfile, game_power_owner: profileState.owner },
    game: { appid: "42", name: "Dante" },
    scope: profileState.scope,
    onScope,
    refresh,
  }),
}));
vi.mock("../tdp/useTdpConflict", () => ({
  useTdpConflict: () => ({
    conflict: false,
    monitorOnly: false,
    takeoverAvailable: false,
    rivals: { plugins: [], hhd: false, powerstation: false },
  }),
}));
vi.mock("../customize/modules", () => ({
  useModules: () => new Set<string>(profileState.powerDisabled ? ["power"] : []),
  setModuleDisabled: vi.fn(() => Promise.resolve()),
}));
vi.mock("../customize/moduleLogic", () => ({ effectiveEnabled: () => true }));
vi.mock("../api", () => ({ setSeenTdpConflictTakeover: vi.fn(() => Promise.resolve()) }));
vi.mock("../components/TdpConflictModal", () => ({ openTdpConflictModal: vi.fn() }));

import { PotenciaProviderMount } from "./providerMounts";

const PowerMount = PotenciaProviderMount as FC<{
  children: ReactNode;
  showProfileSelector?: boolean;
}>;

describe("PotenciaProviderMount profile scope", () => {
  afterEach(() => {
    onScope.mockReset();
    refresh.mockReset();
    profileState.powerDisabled = false;
    profileState.scope = "global";
    profileState.owner = undefined;
    profileState.hasGameProfile = false;
    cleanup();
  });

  it.each([
    [true, "steam", "steam.performance.profile.game"],
    [false, "steam", "tdp.inherit"],
    [true, "pdc", "tdp.inherit"],
    [undefined, undefined, "tdp.inherit"],
  ])("shows the actual profile source for supported=%s owner=%s", (supported, owner, hint) => {
    profileState.scope = "game";
    profileState.owner = owner ? { supported, owner } : undefined;
    render(<PowerMount showProfileSelector><div>power-controls</div></PowerMount>);
    expect(screen.getByText(hint)).toBeTruthy();
    expect(screen.queryByText(hint === "tdp.inherit" ? "steam.performance.profile.game" : "tdp.inherit")).toBeNull();
  });

  it("keeps saved PDC profile presence separate from the Steam source hint", () => {
    profileState.scope = "game";
    profileState.hasGameProfile = true;
    profileState.owner = { supported: true, owner: "steam" };
    render(<PowerMount showProfileSelector><div>power-controls</div></PowerMount>);
    expect(screen.queryByText("steam.performance.profile.game")).toBeNull();
    expect(screen.queryByText("tdp.inherit")).toBeNull();
  });

  it("refreshes a mounted power view when the master switch changes elsewhere", () => {
    const { rerender } = render(<PowerMount><div>power-controls</div></PowerMount>);
    expect(refresh).not.toHaveBeenCalled();

    profileState.powerDisabled = true;
    rerender(<PowerMount><div>power-controls</div></PowerMount>);
    expect(refresh).toHaveBeenCalledTimes(1);

    profileState.powerDisabled = false;
    rerender(<PowerMount><div>power-controls</div></PowerMount>);
    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it("does not add a profile selector when no visible block consumes it", () => {
    render(
      <PowerMount showProfileSelector={false}>
        <div>desktop-power</div>
      </PowerMount>,
    );

    expect(screen.queryByText("tdp.scope.global")).toBeNull();
    expect(screen.getByText("desktop-power")).toBeTruthy();
  });

  it("keeps the shared global and game selector available when TDP is unsupported", () => {
    render(
      <PowerMount showProfileSelector>
        <div>steam-performance</div>
      </PowerMount>,
    );

    expect(screen.getByText("tdp.scope.global")).toBeTruthy();
    fireEvent.click(screen.getByText("tdp.scope.game"));
    expect(onScope).toHaveBeenCalledWith("game");
    expect(screen.getByText("steam-performance")).toBeTruthy();
  });
});
