// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ setMhguRecomp: vi.fn(), setSotcPc: vi.fn() }));
vi.mock("../api", () => api);
vi.mock("../i18n", () => ({ useI18n: () => ({ lang: "es", t: (key: string) => key }) }));
vi.mock("./parts", () => ({
  Label: ({ children }: any) => <h3>{children}</h3>,
  ListCard: ({ children }: any) => <div>{children}</div>,
  ListRow: ({ label, onPress, disabled }: any) => <button onClick={() => { if (!disabled) onPress?.(); }}>{label}</button>,
  Note: ({ children }: any) => <p>{children}</p>,
  SegmentRow: ({ onChange }: any) => <button onClick={() => onChange("performance")}>performance</button>,
}));

import { PortFsr4Switch, portStatusLine } from "./PortFsr4";

afterEach(() => { cleanup(); vi.resetAllMocks(); });

it("turns FSR 4 on with the picked quality in the port on screen, and off again", async () => {
  const onDetail = vi.fn();
  api.setSotcPc.mockResolvedValue({ appid: "7" });
  const off = { state: "off" as const, quality: "quality" as const, bundled: true };
  const { rerender } = render(<PortFsr4Switch appid="7" port="sotc" mod={off} disabled={false} onDetail={onDetail} />);

  fireEvent.click(screen.getByText("performance"));
  expect(api.setSotcPc).not.toHaveBeenCalled();
  await act(async () => { fireEvent.click(screen.getByText("up.activate")); });
  expect(api.setSotcPc).toHaveBeenLastCalledWith("7", "performance");

  rerender(<PortFsr4Switch appid="7" port="sotc" mod={{ ...off, state: "active" }} disabled={false} onDetail={onDetail} />);
  await act(async () => { fireEvent.click(screen.getByText("up.deactivate")); });
  expect(api.setSotcPc).toHaveBeenLastCalledWith("7", null);
  expect(api.setMhguRecomp).not.toHaveBeenCalled();
});

it("only says it works when the port logged FSR 4", () => {
  const t = (key: string) => key;
  const line = (state: any) => portStatusLine("sotc", { state: "active", quality: "quality", bundled: true, verdict: { state } }, t);
  expect(line("active").ok).toBe(true);
  for (const state of ["fsr1", "fsr3", "fsr_off"]) expect(line(state)).toMatchObject({ title: "up.state.installed", tone: "warn" });
  expect(line("pending").ok).toBeUndefined();
});
