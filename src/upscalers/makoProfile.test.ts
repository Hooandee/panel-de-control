// @vitest-environment happy-dom
import { beforeEach, expect, it, vi } from "vitest";
const api = vi.hoisted(() => ({ getMakoStatus: vi.fn(), getUpscalerLaunchReceipt: vi.fn(), setMakoGame: vi.fn(), readAppDetails: vi.fn(), applyManagedLaunch: vi.fn(), setUpscalerLaunchReceipt: vi.fn() }));
vi.mock("../api", () => api);
vi.mock("../launch/steamApi", () => api);
vi.mock("./managedLaunch", () => api);
import { saveMakoProfile } from "./makoProfile";
import { planLaunchOverlay } from "./launchOwnership";
import { setUiEventSink } from "../system/uiEvents";
const previous = { enabled: true, scaling_enabled: true, scaling_factor: 1.5, scaling_sharpness: 0.3, mode: "fixed", multiplier: 3, target_fps: 120, max_multiplier: 3, flow: "quality", performance: false };
beforeEach(() => {
  vi.resetAllMocks();
  api.getMakoStatus.mockResolvedValue({ profiles: { "1": previous } });
  api.setMakoGame.mockResolvedValue({ profile: previous, env: { MAKO_CONFIG: "/home/deck/test config" }, wrappers: ["/home/deck/mako-launch"] });
  api.applyManagedLaunch.mockResolvedValue({ ok: true, preserved: { env: [], wrappers: [] } });
});
it("keeps launch ownership when only frame generation is disabled", async () => {
  await saveMakoProfile("1", 1, { enabled: false });
  expect(api.setMakoGame).toHaveBeenCalledWith("1", { enabled: false });
  expect(api.applyManagedLaunch).toHaveBeenCalledWith("1", 1, "mako", { env: { MAKO_CONFIG: "'/home/deck/test config'" }, wrappers: ["/home/deck/mako-launch"] }, { isNonSteam: false, requireComplete: true, restoreMissing: false, consent: null, restoring: false });
});
it("restores both parts of the profile when the launch change fails", async () => {
  api.applyManagedLaunch.mockResolvedValue({ ok: false, pending: false });
  await expect(saveMakoProfile("1", 1, { scaling_sharpness: 0.9 })).rejects.toThrow("launch_failed");
  expect(api.setMakoGame).toHaveBeenLastCalledWith("1", previous);
});
it("reports a missing shortcut before Mako activation without logging the launch command", async () => {
  const sink = vi.fn();
  setUiEventSink(sink);
  api.getMakoStatus.mockResolvedValue({ profiles: {} });
  api.readAppDetails.mockResolvedValue(null);
  api.getUpscalerLaunchReceipt.mockResolvedValue(null);
  try {
    await expect(saveMakoProfile("2627674104", 2627674104, { enabled: true, engine: 5 }, true)).rejects.toThrow("launch_failed");
  } finally {
    setUiEventSink(null);
  }
  expect(api.setMakoGame).not.toHaveBeenCalled();
  expect(sink).toHaveBeenCalledWith("upscalers", "mako_save", JSON.stringify({
    appid: 2627674104, nonSteam: true, engine: 5, stage: "shortcut", code: "launch_failed",
  }), false);
});
it("protects an external Mako launch configuration on first activation", async () => {
  api.getMakoStatus.mockResolvedValue({ profiles: {} });
  api.getUpscalerLaunchReceipt.mockResolvedValue(null);
  api.readAppDetails.mockResolvedValue({ launch: "mako-launch %command%" });
  await expect(saveMakoProfile("1", 1, { enabled: false, scaling_enabled: true })).rejects.toThrow("mako_foreign");
  expect(api.setMakoGame).not.toHaveBeenCalled();
});
it("protects Skyrim's external Mako configuration alongside a manual SKSE launch", async () => {
  api.getMakoStatus.mockResolvedValue({ profiles: {} });
  api.getUpscalerLaunchReceipt.mockResolvedValue(null);
  api.readAppDetails.mockResolvedValue({
    launch: 'MAKO_PROFILE=manual /opt/mako-launch bash -c \'exec "${@/SkyrimSELauncher.exe/skse64_loader.exe}"\' -- %command%',
  });
  await expect(saveMakoProfile("489830", 489830, { scaling_enabled: true })).rejects.toThrow("mako_foreign");
  expect(api.setMakoGame).not.toHaveBeenCalled();
});
it("retains pending launch recovery instead of rolling back an activation blindly", async () => {
  api.applyManagedLaunch.mockResolvedValue({ ok: false, pending: true });
  await expect(saveMakoProfile("1", 1, { scaling_enabled: true })).rejects.toThrow("launch_failed");
  expect(api.setMakoGame).toHaveBeenCalledTimes(1);
});
it("creates spatial-only profiles without accidentally enabling frame generation", async () => {
  api.getMakoStatus.mockResolvedValue({ profiles: {} });
  api.getUpscalerLaunchReceipt.mockResolvedValue(null);
  api.readAppDetails.mockResolvedValue({ launch: "MANGOHUD=1 %command% -dx12" });
  await saveMakoProfile("1", 1, { scaling_enabled: true, scaling_sharpness: 0.4 });
  expect(api.setMakoGame).toHaveBeenCalledWith("1", { enabled: false, scaling_enabled: true, scaling_sharpness: 0.4 });
});
const receipt = { version: 1, env: [{ name: "MAKO_PROFILE", before: null, applied: "pdc-1" }], wrappers: { before: [], applied: ["/x/mako-launch"], added: ["/x/mako-launch"] } };
it("forgets what it had added once someone removed it by hand, so Mako can be turned on again", async () => {
  api.getMakoStatus.mockResolvedValue({ profiles: {} });
  api.getUpscalerLaunchReceipt.mockResolvedValue(receipt);
  api.readAppDetails.mockResolvedValue({ launch: 'WINEDLLOVERRIDES="dxgi=n,b" %command%' });
  api.setUpscalerLaunchReceipt.mockResolvedValue(true);
  await saveMakoProfile("1", 1, { enabled: true });
  expect(api.setUpscalerLaunchReceipt).toHaveBeenCalledWith("1", "mako", { version: 1, env: [], wrappers: { before: [], applied: [], added: [] } });
  expect(api.applyManagedLaunch).toHaveBeenCalled();
});
it("keeps a receipt whose options are still in place or still being written", async () => {
  api.getMakoStatus.mockResolvedValue({ profiles: {} });
  api.readAppDetails.mockResolvedValue({ launch: "MAKO_PROFILE=pdc-1 /x/mako-launch %command%" });
  api.getUpscalerLaunchReceipt.mockResolvedValue(receipt);
  await saveMakoProfile("1", 1, { enabled: true });
  api.readAppDetails.mockResolvedValue({ launch: "%command%" });
  api.getUpscalerLaunchReceipt.mockResolvedValue({ ...receipt, pending: true });
  await saveMakoProfile("1", 1, { enabled: true });
  expect(api.setUpscalerLaunchReceipt).not.toHaveBeenCalled();
});

it("takes back Panel's own Mako options when its receipt no longer matches them, so Mako can be turned off", async () => {
  const launch = "MAKO_CONFIG=/h/.config/panel-de-control/mako/1/conf.toml MAKO_PROFILE=pdc-1 MAKO_LAUNCH_CONFIG=/h/.config/panel-de-control/mako/1/launcher.conf /h/.local/share/panel-de-control/mako/4.6.0/bin/mako-launch %command%";
  api.readAppDetails.mockResolvedValue({ launch });
  api.getUpscalerLaunchReceipt.mockResolvedValue({ version: 1, env: [{ name: "MAKO_PROFILE", before: null, applied: "pdc-old" }], wrappers: { before: [], applied: ["/old/mako-launch"], added: ["/old/mako-launch"] } });
  api.setUpscalerLaunchReceipt.mockResolvedValue(true);
  api.setMakoGame.mockResolvedValue({ profile: { ...previous, enabled: false }, env: { MAKO_CONFIG: "/h/.config/panel-de-control/mako/1/conf.toml", MAKO_PROFILE: "pdc-1", MAKO_LAUNCH_CONFIG: "/h/.config/panel-de-control/mako/1/launcher.conf" }, wrappers: ["/h/.local/share/panel-de-control/mako/4.6.0/bin/mako-launch"] });
  await saveMakoProfile("1", 1, { enabled: false });
  expect(api.setUpscalerLaunchReceipt).toHaveBeenCalledWith("1", "mako", {
    version: 1,
    env: [{ name: "MAKO_CONFIG", before: null, applied: "/h/.config/panel-de-control/mako/1/conf.toml" }, { name: "MAKO_PROFILE", before: null, applied: "pdc-1" }, { name: "MAKO_LAUNCH_CONFIG", before: null, applied: "/h/.config/panel-de-control/mako/1/launcher.conf" }],
    wrappers: { before: [], applied: ["/h/.local/share/panel-de-control/mako/4.6.0/bin/mako-launch"], added: ["/h/.local/share/panel-de-control/mako/4.6.0/bin/mako-launch"] },
  });
  expect(api.applyManagedLaunch).toHaveBeenCalled();
});
it.each(["", "-panel"] as const)("adopts a lost receipt before removing Mako from slot %s", async slot => {
  const id = "2050650";
  const config = `/home/deck/.config/panel-de-control/mako/${id}${slot}`;
  const wrapper = "/home/deck/.local/share/panel-de-control/mako/5/bin/mako-launch";
  const launch = planLaunchOverlay("MANGOHUD=1 %command% -dx12", {
    env: { MAKO_CONFIG: `${config}/conf.toml`, MAKO_PROFILE: `pdc-${id}`, MAKO_LAUNCH_CONFIG: `${config}/launcher.conf` },
    wrappers: [wrapper],
  })!.value;
  api.getMakoStatus.mockResolvedValue({ profiles: { [id]: previous } });
  api.getUpscalerLaunchReceipt.mockResolvedValue(null);
  api.readAppDetails.mockResolvedValue({ launch });
  api.setMakoGame.mockResolvedValue({ profile: null, env: {}, wrappers: [] });
  api.setUpscalerLaunchReceipt.mockResolvedValue(true);
  await saveMakoProfile(id, Number(id), null);
  const adopted = api.setUpscalerLaunchReceipt.mock.calls[0]?.[2];
  expect(adopted?.wrappers.added).toEqual([wrapper]);
  expect(planLaunchOverlay(launch, { env: {}, wrappers: [] }, adopted)?.value).toBe("MANGOHUD=1 %command% -dx12");
});
it("does not adopt a third-party profile when removing Mako", async () => {
  api.getMakoStatus.mockResolvedValue({ profiles: { "2050650": previous } });
  api.getUpscalerLaunchReceipt.mockResolvedValue(null);
  api.readAppDetails.mockResolvedValue({ launch: "MAKO_CONFIG=/home/deck/.config/panel-de-control/mako/2050651/conf.toml MAKO_PROFILE=pdc-2050651 /home/deck/.local/share/panel-de-control/mako/5/bin/mako-launch %command%" });
  api.setMakoGame.mockResolvedValue({ profile: null, env: {}, wrappers: [] });
  await saveMakoProfile("2050650", 2050650, null);
  expect(api.setUpscalerLaunchReceipt).not.toHaveBeenCalled();
});
it("never takes over options that are not Mako's, nor a Mako wrapper the user gave flags", async () => {
  api.getUpscalerLaunchReceipt.mockResolvedValue(null);
  const own = "/h/.local/share/panel-de-control/mako/4.6.0/bin/mako-launch";
  for (const launch of [
    `MAKO_PROFILE=mine ${own} %command%`,
    `MAKO_PROFILE=pdc-1 ${own} --verbose %command%`,
    `MAKO_CONFIG=/home/deck/my.toml MAKO_PROFILE=pdc-1 ${own} %command%`,
    "MAKO_PROFILE=pdc-1 /opt/mymako/bin/mako-launch %command%",
    `MAKO_PROFILE=pdc-2 MAKO_CONFIG=/h/.config/panel-de-control/mako/1/conf.toml ${own} %command%`,
  ]) {
    api.readAppDetails.mockResolvedValue({ launch });
    await saveMakoProfile("1", 1, { enabled: false });
  }
  expect(api.setUpscalerLaunchReceipt).not.toHaveBeenCalled();
});

it("takes back a shortcut's Mako options, whose profile is its launch identity", async () => {
  const id = "1234567890123";
  const config = `/h/.config/panel-de-control/mako/${id}/conf.toml`;
  api.readAppDetails.mockResolvedValue({ launch: `MAKO_CONFIG=${config} MAKO_PROFILE=pdc-${id} /h/.local/share/panel-de-control/mako/4.6.0/bin/mako-launch %command%` });
  api.getMakoStatus.mockResolvedValue({ profiles: { "ns:game": previous } });
  api.getUpscalerLaunchReceipt.mockResolvedValue({ version: 1, env: [], wrappers: { before: [], applied: ["/old/mako-launch"], added: ["/old/mako-launch"] } });
  api.setUpscalerLaunchReceipt.mockResolvedValue(true);
  api.setMakoGame.mockResolvedValue({ profile: { ...previous, enabled: false }, env: { MAKO_CONFIG: config, MAKO_PROFILE: `pdc-${id}` }, wrappers: ["/h/.local/share/panel-de-control/mako/4.6.0/bin/mako-launch"] });
  await saveMakoProfile("ns:game", 3456789012, { enabled: false }, true);
  expect(api.setUpscalerLaunchReceipt).toHaveBeenCalledWith("ns:game", "mako", expect.objectContaining({ wrappers: expect.objectContaining({ added: ["/h/.local/share/panel-de-control/mako/4.6.0/bin/mako-launch"] }) }));
});

it("puts its options back when they vanished from the launch options while the profile stayed", async () => {
  api.getUpscalerLaunchReceipt.mockResolvedValue(receipt);
  api.readAppDetails.mockResolvedValue({ launch: "" });
  api.setUpscalerLaunchReceipt.mockResolvedValue(true);
  await saveMakoProfile("1", 1, { enabled: true, engine: 5 }, false, { reclaim: true });
  expect(api.setUpscalerLaunchReceipt).toHaveBeenCalledWith("1", "mako", { version: 1, env: [], wrappers: { before: [], applied: [], added: [] } });
  expect(api.applyManagedLaunch).toHaveBeenCalled();
});


it.each(["ns:game", "321"])("removes a shortcut's prior Mako overlay using its stored launch identity (%s)", async appid => {
  const identity = "765";
  const config = `/home/deck/.config/panel-de-control/mako/${identity}-panel`;
  const previous_launch = {
    env: { MAKO_CONFIG: `${config}/conf.toml`, MAKO_PROFILE: `pdc-${identity}`, MAKO_LAUNCH_CONFIG: `${config}/launcher.conf` },
    wrappers: ["/home/deck/.local/share/panel-de-control/mako/5/bin/mako-launch"],
  };
  const launch = planLaunchOverlay("MANGOHUD=1 %command% -dx12", previous_launch)!.value;
  api.getMakoStatus.mockResolvedValue({ profiles: { [appid]: previous } });
  api.getUpscalerLaunchReceipt.mockResolvedValue(null);
  api.readAppDetails.mockResolvedValue({ launch });
  api.setMakoGame.mockResolvedValue({ profile: null, env: {}, wrappers: [], previous_launch });
  api.setUpscalerLaunchReceipt.mockResolvedValue(true);
  await saveMakoProfile(appid, 321, null, true);
  const adopted = api.setUpscalerLaunchReceipt.mock.calls[0]?.[2];
  expect(adopted?.wrappers.added).toEqual(previous_launch.wrappers);
  expect(planLaunchOverlay(launch, { env: {}, wrappers: [] }, adopted)?.value).toBe("MANGOHUD=1 %command% -dx12");

  api.setUpscalerLaunchReceipt.mockClear();
  api.readAppDetails.mockResolvedValue({ launch: launch.replace("/mako/5/", "/mako/4.6.0/") });
  await saveMakoProfile(appid, 321, null, true);
  expect(api.setUpscalerLaunchReceipt).not.toHaveBeenCalled();

  api.readAppDetails.mockResolvedValue({ launch: launch.split(identity).join("766") });
  await saveMakoProfile(appid, 321, null, true);
  expect(api.setUpscalerLaunchReceipt).not.toHaveBeenCalled();
});
