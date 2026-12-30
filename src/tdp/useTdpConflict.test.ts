// @vitest-environment happy-dom
import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ conflict: vi.fn(), take: vi.fn(), disable: vi.fn() }));
vi.mock("../api", () => ({ getTdpConflict: mocks.conflict, takeTdpControl: mocks.take }));
vi.mock("./deckyPlugins", () => ({ disablePlugin: mocks.disable }));

import { useTdpConflict } from "./useTdpConflict";

afterEach(cleanup);

it.each([
  [true, ["PowerTools"]],
  [false, ["PowerTools", "Handheld Daemon"]],
])("names the managers that stay active (HHD lets go: %s)", async (ok, left) => {
  mocks.conflict.mockResolvedValue({ hhd_managing: true, plugins: ["PowerTools", "SimpleDeckyTDP"] });
  mocks.disable.mockImplementation(async (name: string) => name !== "PowerTools");
  mocks.take.mockResolvedValue({ ok, hhd_managing: !ok });
  const { result } = renderHook(() => useTdpConflict(true, true));
  await waitFor(() => expect(result.current.rivals.hhd).toBe(true));
  await act(async () => expect(await result.current.takeAll()).toEqual(left));
});
