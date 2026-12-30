import { expect, it, vi } from "vitest";
vi.mock("../api", () => ({ getMakoStatus: vi.fn(), setMakoGame: vi.fn(), getUpscalerLaunchReceipt: vi.fn() }));
vi.mock("../launch/steamApi", () => ({ readAppDetails: vi.fn(), writeLaunchOptions: vi.fn() }));
import { generatorLaunchBroken, planGenerators, withPart } from "./generatorLaunch";

const wrapper = "/home/deck/.local/share/panel-de-control/mako/5/bin/mako-launch";
it.each([
  ["lsfg", { env: { PDC_LOSSLESS: "1", LSFGVK_PROFILE: "pdc-1", DXVK_HDR: "0" }, wrappers: [] }],
  ["mako", { env: { MAKO_PROFILE: "pdc-1" }, wrappers: [wrapper] }],
] as const)("tells %s's launch options intact from overwritten, removed or shared with another tool", (owner, desired) => {
  const part = { env: desired.env, wrappers: [...desired.wrappers], generates: true };
  const { value, receipt } = planGenerators("MANGOHUD=1 %command% -dx11", null, withPart(null, owner, part))!;
  expect(generatorLaunchBroken(value, receipt, owner)).toBe(false);
  expect(generatorLaunchBroken(`${value} -other`, receipt, owner)).toBe(false);
  expect(generatorLaunchBroken(value.replace("pdc-1", "decky-lsfg-vk"), receipt, owner)).toBe(true);
  expect(generatorLaunchBroken("MANGOHUD=1 %command%", receipt, owner)).toBe(true);
  expect(generatorLaunchBroken(value.replace("%command%", "~/lsfg %command%"), receipt, owner)).toBe(true);
  expect(generatorLaunchBroken(value, null, owner)).toBe(true);
  expect(generatorLaunchBroken("MANGOHUD=1 %command% -dx11", { ...receipt, pending: true }, owner)).toBe(true);
  expect(generatorLaunchBroken('sh -c "%command%"', receipt, owner)).toBe(true);
  expect(generatorLaunchBroken('sh -c "%command%" %command%', receipt, owner)).toBe(false);
});

it("shows HDR again when the record of a game that hid it is gone", () => {
  const part = { env: { PDC_LOSSLESS: "1", LSFGVK_PROFILE: "pdc-1" }, wrappers: [], generates: true };
  const next = withPart(null, "lsfg", part);
  expect(planGenerators("PDC_LOSSLESS=1 LSFGVK_PROFILE=pdc-1 DXVK_HDR=0 %command%", null, next)!.value).not.toContain("DXVK_HDR");
  expect(planGenerators("DXVK_HDR=0 %command%", null, next)!.value).toContain("DXVK_HDR=0");
  expect(planGenerators("DXVK_HDR=1 PDC_LOSSLESS=1 LSFGVK_PROFILE=pdc-1 %command%", null, next)!.value).toContain("DXVK_HDR=1");
});

it("takes its options out of a script even next to a word of the user it can't read", () => {
  const next = withPart(null, "mako", { env: { MAKO_PROFILE: "pdc-1" }, wrappers: [wrapper], generates: true });
  const on = planGenerators('bash -c "cd /x; %command%"', null, next)!;
  const edited = on.value.replace("env ", "env FOO=${FOO:-bar} ");
  expect(planGenerators(edited, on.receipt, withPart(on.receipt, "mako", null))!.value).toBe('bash -c "cd /x; env FOO=${FOO:-bar} %command%"');
});
