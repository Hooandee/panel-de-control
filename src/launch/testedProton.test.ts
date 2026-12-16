// @vitest-environment happy-dom
import { expect, it, vi } from "vitest";
import { assignedProton, changeTestedProton } from "./steamApi";

it("confirms a per-game override and restores automatic only while Panel owns it", async () => {
  const tool = "proton_experimental";
  let selected = "";
  const specify = vi.fn((_id: number, name: string) => { selected = name; });
  vi.stubGlobal("SteamClient", { Apps: {
    RegisterForAppDetails: (_id: number, callback: (d: object) => void) => callback({
      strCompatToolName: selected || "proton_11", nCompatToolPriority: selected ? 250 : 85,
    }),
    SpecifyCompatTool: specify,
  } });
  try {
    expect(await changeTestedProton(1174180, tool, false)).toMatchObject({ compatName: tool, compatPriority: 250 });
    expect(assignedProton(1174180)).toBe(tool);
    expect(await changeTestedProton(1174180, tool, true)).toMatchObject({ compatPriority: 85 });
    expect(specify).toHaveBeenLastCalledWith(1174180, "");
    expect(assignedProton(1174180)).toBeFalsy();
    await changeTestedProton(1174180, tool, false);
    selected = "GE-Proton";
    expect(await changeTestedProton(1174180, tool, true)).toBeNull();
    expect(await changeTestedProton(1174180, tool, false)).toBeNull();
    selected = tool;
    expect(await changeTestedProton(1174180, tool, true)).toBeNull();
    expect(specify).toHaveBeenCalledTimes(3);
    expect(assignedProton(1174180)).toBeFalsy();
  } finally { vi.unstubAllGlobals(); }
});

it("stops claiming a pending change when Steam reports another manual choice", async () => {
  vi.useFakeTimers();
  const tool = "proton_experimental";
  const choices = ["proton_11", "GE-Proton", tool];
  vi.stubGlobal("SteamClient", { Apps: {
    RegisterForAppDetails: (_id: number, callback: (d: object) => void) => {
      const name = choices.shift() ?? tool;
      callback({ strCompatToolName: name, nCompatToolPriority: name === "proton_11" ? 85 : 250 });
    },
    SpecifyCompatTool: vi.fn(),
  } });
  try {
    const change = changeTestedProton(2050650, tool, false);
    await vi.runAllTimersAsync();
    expect(await change).toBeNull();
    expect(assignedProton(2050650)).toBeFalsy();
  } finally {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  }
});

it("never authorizes a Proton change from cached Steam details", async () => {
  vi.useFakeTimers();
  const specify = vi.fn();
  vi.stubGlobal("SteamClient", { Apps: { SpecifyCompatTool: specify } });
  vi.stubGlobal("appDetailsStore", { GetAppDetails: () => ({ strCompatToolName: "proton_11", nCompatToolPriority: 85 }) });
  try {
    const change = changeTestedProton(1174180, "proton_experimental", false);
    await vi.runAllTimersAsync();
    expect(await change).toBeNull();
    expect(specify).not.toHaveBeenCalled();
  } finally {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  }
});
