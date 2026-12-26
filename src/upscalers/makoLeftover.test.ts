import { expect, it, vi } from "vitest";

vi.mock("../api", () => ({ getUpscalerLaunchReceipt: vi.fn() }));
vi.mock("../launch/steamApi", () => ({ readAppDetails: vi.fn(), writeLaunchOptions: vi.fn() }));
vi.mock("../system/uiEvents", () => ({ recordUiEvent: vi.fn() }));

import { adoptedMakoReceipt, hasMakoLeftover, showMakoLeftover, withoutMako, withoutOrphanMakoEnv } from "./makoLeftover";
import { planLaunchOverlay } from "./launchOwnership";

const ownLaunch = (id: string, slot: "" | "-panel" = "") => ({
  env: {
    MAKO_CONFIG: `/home/deck/.config/panel-de-control/mako/${id}${slot}/conf.toml`,
    MAKO_PROFILE: `pdc-${id}`,
    MAKO_LAUNCH_CONFIG: `/home/deck/.config/panel-de-control/mako/${id}${slot}/launcher.conf`,
  },
  wrappers: ["/home/deck/.local/share/panel-de-control/mako/4.6.0/bin/mako-launch"],
});

it.each(["", "-panel"] as const)("adopts and removes only Panel's Mako options in slot %s", slot => {
  const desired = ownLaunch("2050650", slot);
  const installed = planLaunchOverlay("MANGOHUD=1 %command% -dx12", desired)!;
  const adopted = adoptedMakoReceipt(installed.value, "2050650", desired);
  expect(adopted).not.toBeNull();
  const removed = planLaunchOverlay(installed.value, { env: {}, wrappers: [] }, adopted)!;
  expect(removed.value).toBe("MANGOHUD=1 %command% -dx12");
});

it.each(["", "-panel"] as const)("recovers a lost Heroic receipt only for the confirmed profile wrapper %s", slot => {
  const expected = ownLaunch("2627674104", slot);
  expected.wrappers = [expected.env.MAKO_CONFIG.replace("conf.toml", "mako-launch")];
  const original = "MANGOHUD=1 %command% --no-gui";
  const launch = planLaunchOverlay(original, expected)!.value;
  const recovered = adoptedMakoReceipt(launch, "2627674104", expected);
  expect(planLaunchOverlay(launch, {}, recovered)?.value).toBe(original);
  expect(adoptedMakoReceipt(launch, "2627674104", {})).toBeNull();
  expect(adoptedMakoReceipt(launch, "2627674104", ownLaunch("2627674104", slot))).toBeNull();
});

it("does not adopt another game's profile or a third-party Mako wrapper", () => {
  const desired = ownLaunch("2050650");
  const otherGame = planLaunchOverlay("%command%", ownLaunch("2050651"))!.value;
  expect(adoptedMakoReceipt(otherGame, "2050650", desired)).toBeNull();
  const otherWrapper = planLaunchOverlay("%command%", {
    ...desired, wrappers: ["/opt/panel-de-control/mako/5/bin/mako-launch"],
  })!.value;
  expect(adoptedMakoReceipt(otherWrapper, "2050650", desired)).toBeNull();
  const otherSlot = planLaunchOverlay("%command%", ownLaunch("2050650", "-panel"))!.value;
  expect(adoptedMakoReceipt(otherSlot, "2050650", desired)).toBeNull();
  expect(planLaunchOverlay(otherGame, { env: {}, wrappers: [] })!.value).toBe(otherGame);
});

it("takes another tool's Mako out of the launch options and keeps the rest", () => {
  expect(withoutMako("MANGOHUD=1 MAKO_PROFILE=mako ~/.local/bin/mako-run --fps=60 gamemoderun %command% -dx11"))
    .toBe("MANGOHUD=1 gamemoderun %command% -dx11");
  expect(withoutMako("~/.local/bin/mako-run %command%")).toBe("");
});

it("leaves launch options without Mako, or too odd to edit, alone", () => {
  expect(withoutMako("gamemoderun %command%")).toBeNull();
  expect(withoutMako("%command% %command%")).toBeNull();
});

it("only counts Mako that Panel did not add as a leftover", () => {
  const ours = { version: 1 as const, env: [], wrappers: { before: [], applied: ["/x/bin/mako-launch"], added: ["/x/bin/mako-launch"] } };
  expect(hasMakoLeftover("/x/bin/mako-launch %command%", ours)).toBe(false);
  expect(hasMakoLeftover("~/.local/bin/mako-run %command%", null)).toBe(true);
  expect(hasMakoLeftover("~/.local/bin/mako-run %command%", ours)).toBe(true);
  expect(hasMakoLeftover("'/x/bin/mako-launch' %command%", ours)).toBe(false);
  expect(hasMakoLeftover("~/.local/bin/mako-run /x/bin/mako-launch %command%", ours)).toBe(true);
  expect(hasMakoLeftover("~/.local/bin/mako-run gamemoderun %command%", {
    ...ours, wrappers: { before: [], applied: ["gamemoderun"], added: ["gamemoderun"] },
  })).toBe(true);
  expect(hasMakoLeftover("%command%", null)).toBe(false);
});

it("adopts only Panel de Control's shader variables with its Mako profile", () => {
  const expected = {
    env: { ...ownLaunch("1").env, VKBASALT_CONFIG_FILE: "/home/deck/.config/panel-de-control/mako/1/vkBasalt.conf", ENABLE_VKBASALT: "1", VKBASALT_CONFIG_RELOAD: "1" },
    wrappers: ["/home/deck/.local/share/panel-de-control/mako/5/bin/mako-launch"],
  };
  const launch = planLaunchOverlay("%command%", expected)!.value;
  expect(adoptedMakoReceipt(launch, "1", expected)?.env.map(entry => entry.name)).toContain("VKBASALT_CONFIG_FILE");
  expect(adoptedMakoReceipt(launch.replace("vkBasalt.conf", "foreign.conf"), "1", expected)).toBeNull();
  expect(adoptedMakoReceipt(launch, "1", {})?.env.map(entry => entry.name)).not.toContain("ENABLE_VKBASALT");
});

it("shows the earlier-setup notice for an external HDR wrapper even when Mako is not picked", () => {
  expect(showMakoLeftover(false, false, true, true)).toBe(true);
  expect(showMakoLeftover(false, false, true, false)).toBe(false);
  expect(showMakoLeftover(true, false, true, false)).toBe(true);
  expect(showMakoLeftover(true, true, true, true)).toBe(false);
  expect(showMakoLeftover(false, false, false, true)).toBe(false);
});

it("clears every variable Panel's Mako writes, not only the first two", () => {
  const launch = planLaunchOverlay("MANGOHUD=1 %command%", ownLaunch("7855730044838551832"))!.value;
  expect(withoutMako(launch)).toBe("MANGOHUD=1 %command%");
});

it("drops Panel's Mako variables that lost their launcher so Mako can be turned on again", () => {
  const { MAKO_LAUNCH_CONFIG } = ownLaunch("13599620246593881780").env;
  const stuck = `MANGOHUD=1 MAKO_LAUNCH_CONFIG=${MAKO_LAUNCH_CONFIG} %command%`;
  expect(planLaunchOverlay(stuck, ownLaunch("7855730044838551832"))!.preserved.env).toEqual(["MAKO_LAUNCH_CONFIG"]);
  const cleaned = withoutOrphanMakoEnv(stuck, null);
  expect(cleaned).toBe("MANGOHUD=1 %command%");
  expect(planLaunchOverlay(cleaned, ownLaunch("7855730044838551832"))!.preserved.env).toEqual([]);
});

it("leaves the user's Mako variables, live setups and owned ones alone", () => {
  const own = "MAKO_CONFIG=/home/deck/mine.toml %command%";
  expect(withoutOrphanMakoEnv(own, null)).toBe(own);
  const live = planLaunchOverlay("%command%", ownLaunch("1"))!;
  expect(withoutOrphanMakoEnv(live.value, null)).toBe(live.value);
  const wrapperRemoved = live.value.replace(`${ownLaunch("1").wrappers[0]} `, "");
  expect(withoutOrphanMakoEnv(wrapperRemoved, live.receipt)).toBe(wrapperRemoved);
});
