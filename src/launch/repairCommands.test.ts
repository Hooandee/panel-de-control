import { expect, it } from "vitest";
import type { LaunchReceipt } from "../upscalers/launchOwnership";
import { planGenerators } from "../upscalers/generatorLaunch";
import { repairCommands } from "./repairCommands";

const launcher = "/home/deck/.local/share/panel-de-control/mako/5/bin/mako-launch";
const env = {
  MAKO_CONFIG: "/home/deck/.config/panel-de-control/mako/7431761298808361652/conf.toml",
  MAKO_PROFILE: "pdc-7431761298808361652",
};
const mako = `MAKO_CONFIG=${env.MAKO_CONFIG} MAKO_PROFILE=${env.MAKO_PROFILE}`;
// As the editor left it : "~/lsfg %command%" typed in the field for libraries.
const reported = `${mako} WINEDLLOVERRIDES=~/lsfg %command% ~/lsfg ${launcher} %command%`;

it.each([
  [reported, `${mako} ~/lsfg ${launcher} %command%`],
  ["mangohud %command% gamemoderun %command%", "mangohud gamemoderun %command%"],
  ["mangohud %command% mangohud %command%", "mangohud %command%"],
  ["%command% -dx12 %command% -novid", "%command% -dx12 -novid"],
  ["LANG=es %command% -w 1 -h 1 ~/lsfg %command%", "LANG=es ~/lsfg %command% -w 1 -h 1"],
  ["taskset -c 0,1 %command% taskset -c 0,1 mangohud %command%", "taskset -c 0,1 mangohud %command%"],
  ["mangohud --dlsym %command% mangohud --dlsym %command%", "mangohud --dlsym %command%"],
  ["mangohud %command% $HOME/lsfg %command%", "mangohud $HOME/lsfg %command%"],
  ["A=1 %command% A=2 mangohud %command%", "A=2 mangohud %command%"],
  ["%command% %command%", ""],
  ["WINEDLLOVERRIDES=~/lsfg %command% %command%", "WINEDLLOVERRIDES=~/lsfg %command%"],
])("puts %s together around one command", (launch, expected) => {
  expect(repairCommands(launch)).toBe(expected);
});

it.each([
  "gamescope -w 1280 -h 800 -- %command% gamescope -w 1920 -h 1080 -- %command%", "taskset -c 0,1 %command% taskset -c 2,3 %command%",
  "%command% -game /home/deck/mod %command%", "prog -c /a %command% prog -c /b %command%",
  "mangohud %command% +map maps/level1.bsp %command%", "env -i LANG=es %command% mangohud %command%", "LANG=es %command% /usr/bin/env -i mangohud %command%",
  "mangohud %command%", "", 'sh -c "%command%" %command%', "%command% ; %command%", "%command% && ~/done.sh %command%", "a%command% %command%", "%command%\n%command%",
  "A=1 B=$A %command% A=2 mangohud %command%", "A=1 B=${A} %command% A=1 mangohud %command%",
])("leaves %s to the user", (launch) => {
  expect(repairCommands(launch)).toBeNull();
});

const part = { env, wrappers: [launcher], generates: true };
const receipt: LaunchReceipt = {
  version: 1, parts: { mako: part }, generator: "mako",
  env: Object.entries(env).map(([name, applied]) => ({ name, applied, before: null })),
  wrappers: { before: ["~/lsfg"], applied: [launcher], added: [launcher] },
};

it.each([["with its record", receipt], ["without a record", null]])("lets Mako be changed and turned off %s", (_name, record) => {
  const changed = planGenerators(reported, record, { parts: { mako: { ...part, env: { ...env, MAKO_PROFILE: "pdc-2" } } }, generator: "mako" });
  expect(changed?.value.match(/%command%/g)).toHaveLength(1);
  expect(changed?.value).toContain("MAKO_PROFILE=pdc-2");
  expect(changed?.value.split(launcher)).toHaveLength(2);
  expect(planGenerators(reported, record, { parts: {} })?.value).toBe("~/lsfg %command%");
});

it("turns Lossless Scaling off leaving the rest as it is", () => {
  const rest = "gamescope -w 1280 -h 800 -- %command% gamescope -w 1920 -h 1080 -- %command%";
  const lsfg: LaunchReceipt = {
    version: 1, parts: { lsfg: { env: { LSFGVK_PROFILE: "pdc-7" }, wrappers: [], generates: true } }, generator: "lsfg",
    env: [{ name: "LSFGVK_PROFILE", applied: "pdc-7", before: null }], wrappers: { before: [], applied: [], added: [] },
  };
  expect(planGenerators(`LSFGVK_PROFILE=pdc-7 ${rest}`, lsfg, { parts: {} })?.value).toBe(rest);
});

it.each([
  "mangohud %command% gamemoderun %command%", "TEST=pdc-42x mangohud %command% gamemoderun %command%", "TEST=pdc-42 mangohud %command% gamemoderun %command%",
  "MAKO_PROFILE=pdc-42x mangohud %command% gamemoderun %command%",
])("never rewrites repeated commands that carry nothing of Panel's: %s", (launch) => {
  expect(planGenerators(launch, null, { parts: { mako: part }, generator: "mako" })).toBeNull();
});

it.each([
  "LSFGVK_PROFILE=pdc-1 %command% /home/deck/game.iso %command%",
  "LSFGVK_PROFILE=pdc-1 %command% mangohud game.iso %command%",
  `mangohud %command% ${env.MAKO_CONFIG} gamemoderun %command%`,
])("leaves the repair of %s to the player", (launch) => {
  expect(planGenerators(launch, null, { parts: { mako: part }, generator: "mako" })).toBeNull();
  expect(repairCommands(launch)).not.toBeNull();
});

it.each(["LSFG_PROCESS", "LSFGVK_PROFILE"])("changes and turns Lossless Scaling off between repeated commands: %s", (name) => {
  const launch = `${name}=pdc-1 %command% mangohud %command%`;
  const lsfg = { env: { [name]: "pdc-2" }, wrappers: [], generates: true };
  expect(planGenerators(launch, null, { parts: { lsfg }, generator: "lsfg" })?.value).toBe(`${name}=pdc-2 mangohud %command%`);
  expect(planGenerators(launch, null, { parts: {} })?.value).toBe("mangohud %command%");
});
