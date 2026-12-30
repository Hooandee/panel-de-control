import { expect, it, vi } from "vitest";

vi.mock("../api", () => ({ getMakoStatus: vi.fn(), setMakoGame: vi.fn(), getUpscalerLaunchReceipt: vi.fn() }));
vi.mock("../launch/steamApi", () => ({ readAppDetails: vi.fn(), writeLaunchOptions: vi.fn() }));
vi.mock("../system/uiEvents", () => ({ recordUiEvent: vi.fn() }));

import { generatorLaunchBroken, mergedReceipts, planGenerators, withPart } from "./generatorLaunch";
import type { GeneratorOwner, GeneratorPart, LaunchReceipt } from "./launchOwnership";

const WRAPPER = "/home/deck/.local/share/panel-de-control/mako/4.6.0/bin/mako-launch";
const config = (id: string, slot = "") => `/home/deck/.config/panel-de-control/mako/${id}${slot}`;
const mako = (id = "1", slot = "", generates = true): GeneratorPart => ({
  env: { MAKO_CONFIG: `${config(id, slot)}/conf.toml`, MAKO_PROFILE: `pdc-${id}`, MAKO_LAUNCH_CONFIG: `${config(id, slot)}/launcher.conf` },
  wrappers: [WRAPPER], generates,
});
const lossless: GeneratorPart = {
  env: { PDC_LOSSLESS: "1", DISABLE_LSFGVK: "1", LSFGVK_PROFILE: "pdc-1", LSFGVK_CONFIG: "/h/.local/share/panel-de-control/lsfg-vk/conf.toml", ENABLE_GAMESCOPE_WSI: "0", DXVK_HDR: "0" },
  wrappers: [], generates: true,
};
const plan = (launch: string, owner: GeneratorOwner, part: GeneratorPart | null, receipt: LaunchReceipt | null = null) => planGenerators(launch, receipt, withPart(receipt, owner, part))!;

it.each([["mako", mako()], ["lsfg", lossless]] as const)("%s takes the place of whatever generated frames before, and gives it back exactly", (owner, part) => {
  for (const original of [
    "~/lsfg %command%",
    "MANGOHUD=1 /home/deck/lsfg gamemoderun %command% -dx11",
    "gamescope -f -- ~/lsfg %command%",
    "~/.local/bin/mako-run --fps=60 %command%",
    "MAKO_PROFILE=custom ~/.local/bin/mako-run %command% -dx11",
    "LSFGVK_PROFILE=mine ~/lsfg %command%",
    "DXVK_HDR=1 ENABLE_GAMESCOPE_WSI=1 %command%",
  ]) {
    const on = plan(original, owner, part);
    expect(on.preserved, original).toEqual({ env: [], wrappers: [] });
    expect(on.value).not.toMatch(/\/lsfg |mako-run|--fps/);
    for (const [name, value] of Object.entries(part.env)) expect(on.value).toContain(`${name}=${value}`);
    const again = plan(on.value, owner, part, on.receipt);
    expect(again.value).toBe(on.value);
    expect(plan(again.value, owner, null, again.receipt).value).toBe(original);
  }
});

it("gives back how the user presents frames once Lossless Scaling is off", () => {
  const part = { ...lossless, env: { ...lossless.env, VK_LOADER_LAYERS_ENABLE: "VK_LAYER_FROG_gamescope_wsi_x86_64", MESA_VK_WSI_PRESENT_MODE: "fifo" } };
  const original = "MESA_VK_WSI_PRESENT_MODE=mailbox VK_LOADER_LAYERS_ENABLE=*mangohud* %command%";
  const on = plan(original, "lsfg", part);
  expect(on.value).toContain("MESA_VK_WSI_PRESENT_MODE=fifo");
  expect(on.value).toContain("VK_LOADER_LAYERS_ENABLE=*mangohud*,VK_LAYER_FROG_gamescope_wsi_x86_64 ");
  expect(plan(on.value, "lsfg", part, on.receipt).value).toBe(on.value);
  expect(generatorLaunchBroken(on.value, on.receipt, "lsfg")).toBe(false);
  expect(plan(on.value, "lsfg", null, on.receipt).value).toBe(original);
  expect(plan("LSFGVK_PROFILE=pdc-1 MESA_VK_WSI_PRESENT_MODE=mailbox VK_LOADER_LAYERS_ENABLE=*mangohud* %command%", "lsfg", null).value).toBe(original);
  // Without its record, only what Panel wrote goes.
  expect(plan(plan("%command% -dx12", "lsfg", part).value, "lsfg", null).value).toBe("%command% -dx12");
  expect(plan("MESA_VK_WSI_PRESENT_MODE=fifo %command%", "lsfg", null).value).toBe("MESA_VK_WSI_PRESENT_MODE=fifo %command%");
});

it("keeps the GPU vendor the user forced and takes back only Mako's", () => {
  const part = { ...mako(), env: { ...mako().env, force_vk_vendor: "-1" } };
  const on = plan("force_vk_vendor=0 %command%", "mako", part);
  expect(on.value).toContain("force_vk_vendor=-1");
  expect(plan(on.value, "mako", null, on.receipt).value).toBe("force_vk_vendor=0 %command%");
  expect(plan(plan("%command% -dx12", "mako", part).value, "mako", null).value).toBe("%command% -dx12");
  expect(plan("force_vk_vendor=-1 %command%", "mako", null).value).toBe("force_vk_vendor=-1 %command%");
});

it("drops a retired wrapper with its options, and never leaves an option's value to be run as a program", () => {
  const value = (launch: string) => plan(launch, "lsfg", lossless).value.replace(/^(?:\S+=\S+ )+/, "");
  expect(value("mako-run --profile foo gamemoderun %command%")).toBe("gamemoderun %command%");
  expect(value("mako-run --fps 60 ~/my.sh %command%")).toBe("~/my.sh %command%");
  expect(value("mako-run --fps=60 mangohud %command%")).toBe("mangohud %command%");
  expect(value("mako-run --profile fast.toml --ratio 1.5 %command%")).toBe("%command%");
});

it("puts back its options once someone removed them by hand", () => {
  const on = plan("MANGOHUD=1 %command%", "mako", mako());
  for (const edited of ["", "MANGOHUD=1 %command%", on.value.replace(`${WRAPPER} `, ""), on.value.replace("pdc-1", "pdc-old")]) {
    const back = plan(edited, "mako", mako(), on.receipt);
    for (const [name, value] of Object.entries(mako().env)) expect(back.value).toContain(`${name}=${value}`);
    expect(back.value).toContain(WRAPPER);
    expect(back.preserved).toEqual({ env: [], wrappers: [] });
  }
});

it.each(["", "-panel"])("removes its own options in slot %s although their record was lost or no longer matches", (slot) => {
  const on = plan("MANGOHUD=1 %command% -dx12", "mako", mako("2050650", slot));
  const stale: LaunchReceipt = { version: 1, env: [{ name: "MAKO_PROFILE", before: null, applied: "pdc-old" }], wrappers: { before: [], applied: ["/old/mako-launch"], added: ["/old/mako-launch"] }, parts: { mako: mako() }, generator: "mako" };
  for (const receipt of [null, stale]) expect(plan(on.value, "mako", null, receipt).value).toBe("MANGOHUD=1 %command% -dx12");
  const lost = plan(plan("%command% -dx11", "lsfg", lossless).value, "lsfg", lossless);
  expect(plan(lost.value, "lsfg", null, lost.receipt).value).toBe("%command% -dx11");
});

it("removes its own variables whose launcher is gone, and the shaders' with them", () => {
  expect(plan(`MANGOHUD=1 MAKO_LAUNCH_CONFIG=${config("1")}/launcher.conf %command%`, "mako", null).value).toBe("MANGOHUD=1 %command%");
  expect(plan(`VKBASALT_CONFIG_FILE=${config("1")}/vkBasalt.conf ENABLE_VKBASALT=1 VKBASALT_CONFIG_RELOAD=1 %command%`, "mako", null).value).not.toContain("VKBASALT");
});

it("leaves what the user or another tool set up alone", () => {
  for (const launch of [
    "MAKO_CONFIG=/home/deck/mine.toml %command%",
    "MAKO_PROFILE=mine /opt/mymako/bin/mako-launch %command%",
    "ENABLE_VKBASALT=1 VKBASALT_CONFIG_FILE=/home/deck/mine.conf %command%",
    "ENABLE_GAMESCOPE_WSI=1 DISABLE_LSFGVK=1 DXVK_HDR=1 %command%",
    "LSFGVK_PROFILE=decky-lsfg-vk ~/lsfg %command%",
  ]) for (const owner of ["mako", "lsfg"] as const) expect(plan(launch, owner, null).value).toBe(launch);
  const users = plan("ENABLE_GAMESCOPE_WSI=1 DISABLE_LSFGVK=1 %command%", "lsfg", lossless);
  expect(plan(users.value, "lsfg", null, users.receipt).value).toBe("ENABLE_GAMESCOPE_WSI=1 DISABLE_LSFGVK=1 %command%");
});

it("keeps another tool's frame generation while Mako only scales", () => {
  const scaling = plan("~/lsfg %command%", "mako", mako("1", "", false));
  expect(scaling.value).toContain(`~/lsfg ${WRAPPER} %command%`);
  const generating = plan(scaling.value, "mako", mako(), scaling.receipt);
  expect(generating.value).not.toContain("~/lsfg");
  expect(plan(generating.value, "mako", null, generating.receipt).value).toBe("~/lsfg %command%");
});

it.each([["mako", mako()], ["lsfg", lossless]] as const)("%s works in launch options that can't be taken apart, and leaves them letter by letter", (owner, part) => {
  for (const original of ['sh -c "exec %command%"', "bash -c 'cd /games && ~/lsfg %command% -dx11'", "cd /games; %command%", "%command% | tee /tmp/log", 'A="$(id)" %command%']) {
    const on = plan(original, owner, part);
    const words = [...Object.entries(part.env).map(([name, value]) => `${name}=${value}`), ...part.wrappers];
    expect(on.value).toBe(original.replace("%command%", `env ${words.join(" ")} %command%`));
    expect(plan(on.value, owner, part, on.receipt).value).toBe(on.value);
    expect(generatorLaunchBroken(on.value, on.receipt, owner)).toBe(false);
    expect(plan(on.value, owner, null, on.receipt).value).toBe(original);
    // Back to something simple, by hand: the usual place again.
    const simple = plan(`env ${words.join(" ")} %command%`, owner, part, on.receipt);
    expect(simple.value).toBe(plan("%command%", owner, part).value);
  }
});

it("turns Lossless Scaling off even when nothing can be written in the launch options", () => {
  for (const launch of ['sh -c "%command%" %command%', 'sh -c "%command%', 'sh -c "LSFGVK_PROFILE=pdc-1 %command%"']) {
    expect(plan(launch, "lsfg", null).value).toBe(launch);
  }
});

it("keeps what was there before when an earlier Panel's record meets options that can't be taken apart", () => {
  const record: LaunchReceipt = { version: 1, env: [{ name: "DXVK_HDR", before: "1", applied: "0" }], wrappers: { before: ["~/lsfg"], applied: [], added: [] } };
  const launch = "cd /games; DXVK_HDR=0 %command%";
  const merged = mergedReceipts(launch, record, null);
  expect(plan(launch, "lsfg", null, merged).value).toBe("cd /games; DXVK_HDR=1 ~/lsfg %command%");
});

it.each([["mako", mako()], ["lsfg", lossless]] as const)("%s keeps what the user passes through env or after --", (owner, part) => {
  for (const original of ["env DXVK_ASYNC=1 %command%", "gamemoderun env DXVK_ASYNC=1 %command% -novid", "mako-run -- umu-run %command%", 'sh -c "env DXVK_ASYNC=1 %command%"']) {
    let on = plan(original, owner, part);
    for (let again = 0; again < 3; again++) on = plan(on.value, owner, part, on.receipt);
    expect(on.value).toContain(original.includes("umu-run") ? "umu-run" : "DXVK_ASYNC=1");
    expect(plan(on.value, owner, null, on.receipt).value).toBe(original);
  }
});

it("keeps Mako scaling next to Lossless Scaling when it comes from an earlier Panel's record", () => {
  const scaling = mako("1", "", false);
  const record: LaunchReceipt = { version: 1, env: Object.entries(scaling.env).map(([name, applied]) => ({ name, before: null, applied })), wrappers: { before: [], applied: [WRAPPER], added: [WRAPPER] } };
  const launch = plan("%command%", "mako", scaling).value;
  const on = plan(launch, "lsfg", lossless, mergedReceipts(launch, null, record, undefined, false));
  expect(on.value).toContain(WRAPPER);
  expect(on.value).toContain("PDC_LOSSLESS=1");
});

it("forgets what a change cut short left behind, instead of taking it for the user's", () => {
  const on = plan("%command% -dx12", "lsfg", lossless);
  const next = { ...lossless, env: { ...lossless.env, ENABLE_GAMESCOPE_WSI: "1" } };
  const wanted = plan(on.value, "lsfg", next, on.receipt);
  const pending: LaunchReceipt = { ...wanted.receipt, parts: on.receipt.parts, generator: on.receipt.generator, pending: true };
  expect(plan(on.value, "lsfg", null, pending).value).toBe("%command% -dx12");
  const again = plan(on.value, "lsfg", next, pending);
  expect(plan(again.value, "lsfg", null, again.receipt).value).toBe("%command% -dx12");
});

it("keeps what the user changed after a change whose record was cut short", () => {
  const sdr = { ...lossless, env: { ...lossless.env, ENABLE_GAMESCOPE_WSI: "0", DXVK_HDR: "0" } };
  const hdr = { ...lossless, env: { ...lossless.env, ENABLE_GAMESCOPE_WSI: "1", MESA_VK_WSI_PRESENT_MODE: "fifo" } };
  const on = plan("%command%", "lsfg", sdr);
  const wanted = plan(on.value, "lsfg", hdr, on.receipt);
  const env = [...new Map([...on.receipt.env, ...wanted.receipt.env].map((entry) => [entry.name, entry])).values()];
  const pending: LaunchReceipt = { ...wanted.receipt, env, parts: on.receipt.parts, generator: on.receipt.generator, pending: true };
  const again = plan(wanted.value.replace("ENABLE_GAMESCOPE_WSI=1", "ENABLE_GAMESCOPE_WSI=0"), "lsfg", hdr, pending);
  expect(plan(again.value, "lsfg", null, again.receipt).value).toBe("ENABLE_GAMESCOPE_WSI=0 %command%");
  // Cut before Steam had it, with something else of the user's changed since.
  const before = plan(on.value.replace("DXVK_HDR=0", "DXVK_HDR=1"), "lsfg", hdr, pending);
  expect(plan(before.value, "lsfg", null, before.receipt).value).toBe("DXVK_HDR=1 %command%");
});

it("takes its layers out of a list edited inside a command it can't take apart", () => {
  const part = { ...lossless, env: { ...lossless.env, VK_LOADER_LAYERS_ENABLE: "VK_LAYER_FROG_gamescope_wsi_x86_64,VK_LAYER_FROG_gamescope_wsi" } };
  const on = plan('sh -c "exec %command%"', "lsfg", part);
  const off = plan(on.value.replace("VK_LOADER_LAYERS_ENABLE=", "VK_LOADER_LAYERS_ENABLE=*obs*,"), "lsfg", null, on.receipt);
  expect(off.value).toBe('sh -c "exec env VK_LOADER_LAYERS_ENABLE=*obs* %command%"');
  const only = plan('sh -c "exec %command%"', "mako", mako());
  const theirs = "VK_LOADER_LAYERS_ENABLE=*obs*,VK_LAYER_FROG_gamescope_wsi";
  expect(plan(only.value.replace("env ", `env ${theirs} `), "mako", null, only.receipt).value).toBe(`sh -c "exec env ${theirs} %command%"`);
});

it("keeps the layers the user adds next to Panel's and takes back only its own", () => {
  const part = { ...lossless, env: { ...lossless.env, VK_LOADER_LAYERS_ENABLE: "VK_LAYER_FROG_gamescope_wsi_x86_64" } };
  const on = plan("VK_LOADER_LAYERS_ENABLE=*mangohud* %command%", "lsfg", part);
  const edited = on.value.replace("*mangohud*,", "*mangohud*,*obs*,");
  expect(plan(edited, "lsfg", null, on.receipt).value).toBe("VK_LOADER_LAYERS_ENABLE=*mangohud*,*obs* %command%");
  expect(plan(edited, "lsfg", part, on.receipt).value).toContain("VK_LOADER_LAYERS_ENABLE=*mangohud*,*obs*,VK_LAYER_FROG_gamescope_wsi_x86_64 ");
});

it("does not call broken what only has another order", () => {
  const on = plan("%command% -dx12", "mako", mako());
  expect(generatorLaunchBroken(on.value.replace(" %command%", " mangohud %command%"), on.receipt, "mako")).toBe(false);
  expect(generatorLaunchBroken(`DXVK_HUD=fps ${on.value}`, on.receipt, "mako")).toBe(false);
  expect(generatorLaunchBroken(on.value.replace(WRAPPER, ""), on.receipt, "mako")).toBe(true);
  expect(generatorLaunchBroken(on.value.replace(WRAPPER, `taskset -c ${WRAPPER} 0,1`), on.receipt, "mako")).toBe(true);
  const pinned = plan("taskset -c 0,1 %command%", "mako", mako());
  expect(generatorLaunchBroken(pinned.value, pinned.receipt, "mako")).toBe(false);
  expect(generatorLaunchBroken(`taskset -c 0,1 ${WRAPPER} mangohud %command%`.replace(/^/, pinned.value.split(" ").filter((word) => word.includes("=")).join(" ") + " "), pinned.receipt, "mako")).toBe(false);
});
