// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { AnalyticsSetting } from "./AnalyticsSetting";

const api = vi.hoisted(() => ({
  productAnalyticsEnabled: vi.fn(),
  productAnalyticsPendingDisable: vi.fn(),
  setProductAnalytics: vi.fn(),
}));
vi.mock("../api", () => api);
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
vi.mock("@decky/ui", () => ({
  ToggleField: ({ checked, disabled, onChange }: { checked: boolean; disabled: boolean; onChange: (v: boolean) => void }) =>
    <input type="checkbox" checked={checked} disabled={disabled} onChange={() => onChange(!checked)} />,
  Focusable: ({ onClick, children }: React.ComponentProps<"button">) => <button onClick={onClick}>{children}</button>,
}));
afterEach(() => { cleanup(); vi.resetAllMocks(); });

it("retries only the failed opt-out after closing and reopening settings", async () => {
  api.productAnalyticsPendingDisable.mockResolvedValueOnce(false).mockResolvedValue(true);
  api.productAnalyticsEnabled.mockResolvedValue(true);
  api.setProductAnalytics.mockRejectedValueOnce(new Error("disk")).mockResolvedValue(false);
  const first = render(<AnalyticsSetting />);
  fireEvent.click(await screen.findByRole("checkbox"));
  expect((await screen.findByRole("alert")).textContent).toContain("pendingDisable");
  first.unmount();
  render(<AnalyticsSetting />);
  const retry = await screen.findByText("load.retry");
  expect((screen.getByRole("checkbox") as HTMLInputElement).disabled).toBe(true);
  fireEvent.click(retry);
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  expect(api.setProductAnalytics.mock.calls).toEqual([[false], [false]]);
  expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
});

it("retries an unknown preference by reading, never by opting in", async () => {
  api.productAnalyticsPendingDisable.mockRejectedValueOnce(new Error()).mockResolvedValue(false);
  api.productAnalyticsEnabled.mockResolvedValue(false);
  render(<AnalyticsSetting />);
  fireEvent.click(await screen.findByText("load.retry"));
  expect((await screen.findByRole("checkbox") as HTMLInputElement).checked).toBe(false);
  expect(api.setProductAnalytics).not.toHaveBeenCalled();
});
