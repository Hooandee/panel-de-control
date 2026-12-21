// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

const drift = vi.hoisted(() => ({ findDrift: vi.fn(), switchVersion: vi.fn() }));
vi.mock("./losslessSwitch", () => ({ findDrift: drift.findDrift }));
const branch = vi.hoisted(() => ({ changed: null as (() => void) | null }));
vi.mock("./losslessBranch", () => ({ watchLosslessBranch: (changed: () => void) => { branch.changed = changed; return () => {}; } }));
vi.mock("./losslessSwitchRunner", async () => ({ ...(await vi.importActual<object>("./losslessSwitchRunner")), switchVersion: drift.switchVersion }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string, params?: Record<string, string>) => params ? `${key}:${Object.values(params).join(",")}` : key }) }));
vi.mock("../components/QamAction", () => ({ QamAction: ({ children, onPress }: { children: unknown; onPress: () => void }) => <button onClick={onPress}>{children as never}</button> }));

import { LosslessDrift } from "./LosslessDrift";

afterEach(() => { cleanup(); vi.resetAllMocks(); });

it("names the games Steam's branch leaves without frames and moves them to the branch's option", async () => {
  drift.findDrift.mockResolvedValueOnce({ to: "lsfg4", count: 2 }).mockResolvedValue(null);
  drift.switchVersion.mockResolvedValue({ moved: 2, failed: 0, skipped: 0 });
  const changed = vi.fn();
  const installed = () => true;
  render(<LosslessDrift installed={installed} onChanged={changed} />);
  expect(await screen.findByText("up.switch.drift:2")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "up.switch.driftFix:Lossless Scaling 4" }));
  await waitFor(() => expect(screen.queryByText("up.switch.drift:2")).toBeNull());
  expect(drift.switchVersion.mock.calls[0].slice(0, 3)).toEqual(["lsfg4", undefined, null]);
  expect(changed).toHaveBeenCalledOnce();
});

it("shows nothing while the profiles match Steam's branch", async () => {
  drift.findDrift.mockResolvedValue(null);
  const { container } = render(<LosslessDrift installed={() => true} onChanged={vi.fn()} />);
  await waitFor(() => expect(drift.findDrift).toHaveBeenCalled());
  expect(container.textContent).toBe("");
});

it("checks again when the branch changes in Steam while Escaladores is open", async () => {
  drift.findDrift.mockResolvedValueOnce(null).mockResolvedValue({ to: "lsfg3", count: 1 });
  render(<LosslessDrift installed={() => true} onChanged={vi.fn()} />);
  await waitFor(() => expect(drift.findDrift).toHaveBeenCalledOnce());
  branch.changed?.();
  expect(await screen.findByText("up.switch.drift:1")).toBeTruthy();
});
