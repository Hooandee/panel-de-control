// @vitest-environment happy-dom
import { cleanup, render } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const refresh = vi.hoisted(() => vi.fn());
const profileState = vi.hoisted(() => ({ powerDisabled: false }));

vi.mock("@decky/api", () => ({ toaster: { toast: vi.fn() } }));
vi.mock("@decky/ui", () => ({
  Focusable: ({ children, ...props }: { children: ReactNode }) => <div {...props}>{children}</div>,
  PanelSectionRow: ({ children }: { children: ReactNode }) => <div>{children}</div>,
}));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
vi.mock("../tdp/useTdp", () => ({
  useTdp: () => ({
    tdp: { supported: false },
    game: { appid: "42", name: "Dante" },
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

describe("PotenciaProviderMount", () => {
  afterEach(() => {
    refresh.mockReset();
    profileState.powerDisabled = false;
    cleanup();
  });

  it("refreshes a mounted power view when the master switch changes elsewhere", () => {
    const { rerender } = render(<PotenciaProviderMount><div>power-controls</div></PotenciaProviderMount>);
    expect(refresh).not.toHaveBeenCalled();

    profileState.powerDisabled = true;
    rerender(<PotenciaProviderMount><div>power-controls</div></PotenciaProviderMount>);
    expect(refresh).toHaveBeenCalledTimes(1);

    profileState.powerDisabled = false;
    rerender(<PotenciaProviderMount><div>power-controls</div></PotenciaProviderMount>);
    expect(refresh).toHaveBeenCalledTimes(2);
  });
});
