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
    selected = "GE-Proton";
    expect(await changeTestedProton(1174180, tool, true)).toBeNull();
    expect(await changeTestedProton(1174180, tool, false)).toBeNull();
    expect(specify).toHaveBeenCalledTimes(1);
    selected = tool;
    expect(await changeTestedProton(1174180, tool, true)).toMatchObject({ compatPriority: 85 });
    expect(specify).toHaveBeenLastCalledWith(1174180, "");
    expect(assignedProton(1174180)).toBeFalsy();
  } finally { vi.unstubAllGlobals(); }
});
