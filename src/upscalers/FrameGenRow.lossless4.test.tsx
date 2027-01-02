// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
const api = vi.hoisted(() => ({ refreshFrameGenEngine: vi.fn(), getMakoStatus: vi.fn(), getMakoRuntime: vi.fn(), installMako: vi.fn(), setMakoGame: vi.fn(), getUpscalerLaunchReceipt: vi.fn(), setUpscalerLaunchReceipt: vi.fn(), managedLaunch: vi.fn(), readAppDetails: vi.fn(), getLsfgStatus: vi.fn(), adoptForeignLsfg: vi.fn(), installLsfg: vi.fn(), setLsfgGame: vi.fn(), restoreForeignLsfg: vi.fn(), confirmLsfgClear: vi.fn() }));
const repair = vi.hoisted(() => ({ needsGeneratorRepair: vi.fn(), generatorInUse: vi.fn() }));
vi.mock("./generatorRepair", () => repair);
vi.mock("../api", () => api);
vi.mock("../components/ContainedSlider", () => ({ ContainedSlider: () => null }));
vi.mock("./managedLaunch", () => ({ applyManagedLaunch: api.managedLaunch }));
const steam = vi.hoisted(() => ({ branch: "lsfg-vk", changed: null as (() => void) | null }));
vi.mock("./losslessBranch", async () => ({ ...(await vi.importActual<object>("./losslessBranch")),
  readLosslessBranch: vi.fn(async () => ({ selected: steam.branch, available: true, supported: true })), switchLosslessBranch: vi.fn(),
  watchLosslessBranch: (changed: () => void) => { steam.changed = changed; return () => {}; } }));
vi.mock("../launch/steamApi", () => ({ readAppDetails: api.readAppDetails, writeLaunchOptions: vi.fn() }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string, params?: Record<string, string>) => params?.count ? `${key}:${params.count}` : params?.name ? `${key}:${params.name}` : key }) }));
vi.mock("../components/NoticeCard", () => ({ NoticeCard: () => null }));
vi.mock("../components/ExperimentalBadge", () => ({ ExperimentalBadge: ({ children }: any) => <span>{children}</span> }));
vi.mock("./parts", () => ({
  Note: ({ children }: any) => <div>{children}</div>,
  ActionButton: ({ label, onPress, disabled, busy }: any) => <button disabled={disabled || busy} onClick={onPress}>{label}</button>,
  PickerButton: ({ label, value, options, onChange, disabled, badge }: any) => <><select aria-label={label} value={value} disabled={disabled} onChange={e => onChange(e.target.value)}>{options.map((o: any) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>{badge}</>,
  Label: ({ children }: any) => <div>{children}</div>, ListCard: ({ children }: any) => <div>{children}</div>,
  ListRow: ({ label, onPress, disabled }: any) => onPress ? <button onClick={onPress} disabled={disabled}>{label}</button> : <div>{label}</div>, Notice: ({ children }: any) => <div>{children}</div>, Row: ({ children }: any) => <div>{children}</div>,
}));
// The switch's steps are covered in losslessSwitch.test.ts; here they're mocked and the real runner drives them.
const flow = vi.hoisted(() => ({ prepareVersion: vi.fn(), moveOtherGames: vi.fn() }));
vi.mock("./losslessSwitch", async () => ({ ...(await vi.importActual<object>("./losslessSwitch")), ...flow }));
import { FrameGenRow } from "./FrameGenRow";
import { keepLosslessLaunch } from "./losslessSwitch";

const props = { appid: "1", liveAppid: 1, isNonSteam: false, gameRunning: false, routes: {}, inputs: {}, optiscaler: { fg: "off" as const, route: "game" as const }, installedRoute: null, gpu: "amd", onOptiscaler: vi.fn() };
const lsfg = (profiles = {}) => ({ installed: true, lossless: true, version: "lsfg-vk-2.1.0", dll: "/lossless/lsfg-vk.dll", lsfg4: true, profiles });
// Lossless Scaling 4 as an earlier Panel set it up, on Mako 5.9.
const onMako = { engine: 5, lsfg4: true, enabled: true, mode: "fixed", multiplier: 3, target_fps: 120, max_multiplier: 3, flow: "balanced", fg_mode: "balanced", performance: false };
const mako = (extra = {}) => ({ installed: true, ready: true, supported: true, reason: null, dll: true, foreign: false, version: "4.6.0", profiles: {},
  v5: { installed: true, ready: true, reason: null, version: "5.9.0" }, lsfg4_games: [], ...extra });

beforeEach(() => {
  repair.needsGeneratorRepair.mockResolvedValue(false);
  repair.generatorInUse.mockResolvedValue(null);
  api.refreshFrameGenEngine.mockResolvedValue({ state: "current", version: "2.1.0" });
  api.readAppDetails.mockResolvedValue({ launch: "" });
  api.getUpscalerLaunchReceipt.mockResolvedValue(null);
  api.managedLaunch.mockResolvedValue({ ok: true, preserved: { env: [], wrappers: [] } });
  api.setLsfgGame.mockResolvedValue({ env: { LSFGVK_PROFILE: "pdc-1" }, profile: {} });
  flow.prepareVersion.mockResolvedValue(async () => {});
  flow.moveOtherGames.mockResolvedValue({ moved: 0, failed: 0, skipped: 0 });
  steam.branch = "lsfg-vk";
});
afterEach(() => { cleanup(); vi.resetAllMocks(); });

it("lists Mako 5.9, Lossless Scaling 4, Mako 4.6 Lossless and 3.1 in that order, with no notice about versions", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ "20": { multiplier: 2, flow_scale: 0.75, performance: true } }));
  api.getMakoStatus.mockResolvedValue(mako());
  render(<FrameGenRow {...props} />);
  const select = await screen.findByRole("combobox", { name: "up.fg.title" });
  await waitFor(() => expect(screen.getByRole("option", { name: "Lossless Scaling 4" })).toBeTruthy());
  expect(screen.getByRole("option", { name: "Lossless Scaling 3.1" })).toBeTruthy();
  const order = [...(select as HTMLSelectElement).options].map((option) => option.value);
  expect(order.slice(1, 5)).toEqual(["mako5", "lsfg4", "mako", "lsfg"]);
  fireEvent.change(select, { target: { value: "lsfg4" } });
  expect(await screen.findByText("up.fg.new")).toBeTruthy();
  expect(screen.getByRole("button", { name: "up.activate:Lossless Scaling 4" })).toBeTruthy();
  expect(flow.prepareVersion).not.toHaveBeenCalled();
});

it.each([["intel", true], ["amd", false]])("warns on %s that it costs too much: %s", async (gpu, warned) => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ "1": { multiplier: 2, flow_scale: 0.75, performance: false, model: "lsfg-4.0" } }));
  api.getMakoStatus.mockResolvedValue(mako());
  render(<FrameGenRow {...props} gpu={gpu} />);
  expect(await screen.findByText("up.fg.new")).toBeTruthy();
  expect(!!screen.queryByText("up.lsfg4.intel")).toBe(warned);
});

it("is not offered without Lossless Scaling or on ARM, and needs no Mako", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...lsfg(), lossless: false, dll: null });
  api.getMakoStatus.mockResolvedValue(mako());
  const { unmount } = render(<FrameGenRow {...props} />);
  await screen.findByRole("combobox", { name: "up.fg.title" });
  expect(screen.queryByRole("option", { name: "Lossless Scaling 4" })).toBeNull();
  unmount();
  api.getLsfgStatus.mockResolvedValue({ ...lsfg(), arm: true });
  const arm = render(<FrameGenRow {...props} />);
  await screen.findByRole("combobox", { name: "up.fg.title" });
  expect(screen.queryByRole("option", { name: "Lossless Scaling 4" })).toBeNull();
  arm.unmount();
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako({ supported: false }));
  render(<FrameGenRow {...props} />);
  expect(await screen.findByRole("option", { name: "Lossless Scaling 4" })).toBeTruthy();
});

it("activates in one click on lsfg-vk with LSFG 4.0, keeping the game's 3.1 settings, and moves the other games", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ "1": { name: "pdc-1", multiplier: 3, flow_scale: 0.5, performance: true, model: "lsfg-3.1" } }));
  api.getMakoStatus.mockResolvedValue(mako());
  flow.moveOtherGames.mockResolvedValue({ moved: 2, failed: 0, skipped: 0 });
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg4" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.save:Lossless Scaling 4" }));
  await waitFor(() => expect(flow.moveOtherGames).toHaveBeenCalledWith("1", null));
  expect(flow.prepareVersion).toHaveBeenCalledWith("lsfg4", "1", expect.any(Function));
  expect(api.setLsfgGame).toHaveBeenCalledWith("1", expect.objectContaining({ multiplier: 3, flow_scale: 0.5, model: "lsfg-4.0" }));
  expect(api.setMakoGame).not.toHaveBeenCalled();
  expect(props.onOptiscaler).toHaveBeenCalledWith("off", null);
  expect(await screen.findByText("up.switch.moved:2")).toBeTruthy();
});

it("shows Steam's download as the button state and explains a timeout", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako());
  let fail: (error: Error) => void = () => {};
  flow.prepareVersion.mockImplementation((_version: string, _appid: string, phase: (value: string) => void) => { phase("download"); return new Promise((_, reject) => { fail = reject; }); });
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg4" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.activate:Lossless Scaling 4" }));
  expect(await screen.findByRole("button", { name: "up.switch.download:Lossless Scaling 4" })).toBeTruthy();
  fail(new Error("lsfg4_timeout"));
  expect(await screen.findByText("up.switch.timeout")).toBeTruthy();
  expect(api.setLsfgGame).not.toHaveBeenCalled();
});

it("shows an active Lossless Scaling 4 game with lsfg-vk's controls, without the light model 4.0 lacks", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ "1": { name: "pdc-1", multiplier: 2, flow_scale: 0.75, performance: true, model: "lsfg-4.0" } }));
  api.getMakoStatus.mockResolvedValue(mako());
  render(<FrameGenRow {...props} />);
  await waitFor(() => expect((screen.getByRole("combobox", { name: "up.fg.title" }) as HTMLSelectElement).value).toBe("lsfg4"));
  expect(screen.getByRole("combobox", { name: "up.lsfg.multiplier" })).toBeTruthy();
  expect(screen.queryByText("up.lsfg.light")).toBeNull();
  expect(screen.getByRole("button", { name: "up.deactivate:Lossless Scaling 4" })).toBeTruthy();
});

it("says when Steam's DLL lacks LSFG 4.0, so lsfg-vk runs 3.1 meanwhile", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...lsfg({ "1": { name: "pdc-1", multiplier: 2, flow_scale: 0.75, performance: false, model: "lsfg-4.0" } }), lsfg4: false });
  api.getMakoStatus.mockResolvedValue(mako());
  render(<FrameGenRow {...props} />);
  expect(await screen.findByText("up.lsfg4.waiting")).toBeTruthy();
});

it("switches a game between both models on lsfg-vk without touching Mako", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ "1": { name: "pdc-1", multiplier: 4, flow_scale: 0.75, performance: false, model: "lsfg-4.0" } }));
  api.getMakoStatus.mockResolvedValue(mako());
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.save:Lossless Scaling 3.1" }));
  await waitFor(() => expect(api.setLsfgGame).toHaveBeenCalledWith("1", expect.objectContaining({ multiplier: 4, model: "lsfg-3.1" })));
  expect(flow.prepareVersion).toHaveBeenCalledWith("lsfg3", "1", expect.any(Function));
  expect(api.setMakoGame).not.toHaveBeenCalled();
});

it("activates Mako 4.6 Lossless in one click: the lsfg-vk branch, then this game, then the other games", async () => {
  const order: string[] = [];
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako({ lsfg4_games: ["20"] }));
  api.setMakoGame.mockImplementation(async (_appid: string, config: unknown) => { order.push("save"); return { env: {}, wrappers: ["/mako-launch"], profile: config }; });
  flow.prepareVersion.mockImplementation(async () => { order.push("prepare"); return async () => {}; });
  flow.moveOtherGames.mockImplementation(async () => { order.push("move"); return { moved: 1, failed: 0, skipped: 0 }; });
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.activate:Mako 4.6 Lossless" }));
  expect(await screen.findByText("up.switch.moved:1")).toBeTruthy();
  expect(order).toEqual(["prepare", "save", "move"]);
  expect(flow.prepareVersion).toHaveBeenCalledWith("mako4", "1", expect.any(Function));
  expect(api.setMakoGame).toHaveBeenCalledWith("1", expect.objectContaining({ engine: 4, lsfg4: false }));
});

it("puts the branch back and moves no game when this one cannot be switched", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako());
  api.setMakoGame.mockRejectedValue(new Error("mako_conflict"));
  api.setLsfgGame.mockRejectedValue(new Error("lsfg_conflict"));
  const rollback = vi.fn(async () => {});
  flow.prepareVersion.mockResolvedValue(rollback);
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.activate:Mako 4.6 Lossless" }));
  await waitFor(() => expect(rollback).toHaveBeenCalledOnce());
  fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg4" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.activate:Lossless Scaling 4" }));
  await waitFor(() => expect(rollback).toHaveBeenCalledTimes(2));
  expect(flow.moveOtherGames).not.toHaveBeenCalled();
});

it("says when games that aren't installed kept Lossless Scaling 4 on Mako", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako({ lsfg4_games: ["20", "30"] }));
  flow.moveOtherGames.mockResolvedValue({ moved: 1, failed: 0, skipped: 1 });
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.activate:Lossless Scaling 3.1" }));
  expect(await screen.findByText("up.switch.skipped:1")).toBeTruthy();
});

it("a game saved while Steam left lsfg-vk isn't shown as active: activating it switches the branch back", async () => {
  steam.branch = "";
  api.getLsfgStatus.mockResolvedValue(lsfg({ "1": { name: "pdc-1", multiplier: 3, flow_scale: 0.5, flow_manual: false, performance: true } }));
  api.getMakoStatus.mockResolvedValue(mako());
  render(<FrameGenRow {...props} />);
  await waitFor(() => expect((screen.getByRole("combobox", { name: "up.fg.title" }) as HTMLSelectElement).value).toBe("lsfg"));
  fireEvent.click(await screen.findByRole("button", { name: "up.reactivate:Lossless Scaling 3.1" }));
  await waitFor(() => expect(flow.prepareVersion).toHaveBeenCalledWith("lsfg3", "1", expect.any(Function)));
  await waitFor(() => expect(api.setLsfgGame).toHaveBeenCalledWith("1", expect.objectContaining({ multiplier: 3, flow_scale: 0.5, model: "lsfg-3.1" })));
});

it("a game still on Lossless Scaling 4 through Mako offers to turn it back on, which moves it to lsfg-vk", async () => {
  steam.branch = "";
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako({ profiles: { "1": onMako }, lsfg4_games: ["1"] }));
  api.setMakoGame.mockResolvedValue({ env: {}, wrappers: [], profile: { ...onMako, enabled: false } });
  render(<FrameGenRow {...props} />);
  await waitFor(() => expect((screen.getByRole("combobox", { name: "up.fg.title" }) as HTMLSelectElement).value).toBe("lsfg4"));
  expect(screen.queryByRole("combobox", { name: "up.mako.fgMode" })).toBeNull();
  fireEvent.click(await screen.findByRole("button", { name: "up.reactivate:Lossless Scaling 4" }));
  await waitFor(() => expect(flow.prepareVersion).toHaveBeenCalledWith("lsfg4", "1", expect.any(Function)));
  await waitFor(() => expect(api.setLsfgGame).toHaveBeenCalledWith("1", expect.objectContaining({ multiplier: 3, flow_scale: 0.75, model: "lsfg-4.0" })));
  expect(api.setMakoGame).toHaveBeenCalledWith("1", expect.objectContaining({ enabled: false }));
});

it("follows Steam's branch while open: a game whose branch came back shows as active again", async () => {
  steam.branch = "";
  api.getLsfgStatus.mockResolvedValue(lsfg({ "1": { name: "pdc-1", multiplier: 2, flow_scale: 0.75, performance: true, model: "lsfg-4.0" } }));
  api.getMakoStatus.mockResolvedValue(mako());
  render(<FrameGenRow {...props} />);
  expect(await screen.findByRole("button", { name: "up.reactivate:Lossless Scaling 4" })).toBeTruthy();
  steam.branch = "lsfg-vk";
  steam.changed?.();
  expect(await screen.findByRole("button", { name: "up.deactivate:Lossless Scaling 4" })).toBeTruthy();
});

it("another beta says nothing about which option runs, and Turn back on is disabled when it couldn't start", async () => {
  steam.branch = "beta";
  api.getLsfgStatus.mockResolvedValue(lsfg({ "1": { name: "pdc-1", multiplier: 2, flow_scale: 0.75, performance: true } }));
  api.getMakoStatus.mockResolvedValue(mako());
  const { unmount } = render(<FrameGenRow {...props} />);
  expect(await screen.findByRole("button", { name: "up.deactivate:Lossless Scaling 3.1" })).toBeTruthy();
  unmount();
  steam.branch = "";
  api.getLsfgStatus.mockResolvedValue({ ...lsfg({ "1": { name: "pdc-1", multiplier: 2, flow_scale: 0.75, performance: true } }), lossless: false });
  render(<FrameGenRow {...props} />);
  // Without Lossless Scaling there's no 4 on offer, so the option goes by its plain name.
  expect((await screen.findByRole("button", { name: "up.reactivate:Lossless Scaling" }) as HTMLButtonElement).disabled).toBe(true);
});

it("offers the game's HDR only on an HDR screen, and a running game has to restart for it", async () => {
  const profile = { name: "Game", multiplier: 2, flow_scale: 0.75, performance: true, model: "lsfg-4.0" };
  api.getLsfgStatus.mockResolvedValue(lsfg({ "1": profile }));
  api.getMakoStatus.mockResolvedValue(mako());
  const view = render(<FrameGenRow {...props} gameRunning />);
  await screen.findByRole("combobox", { name: "up.lsfg.multiplier" });
  expect(screen.queryByRole("button", { name: "up.fg.hdr" })).toBeNull();
  view.unmount();

  api.getLsfgStatus.mockResolvedValue({ ...lsfg({ "1": profile }), hdr_screen: true });
  api.setLsfgGame.mockResolvedValue({ env: {}, profile: { ...profile, hdr: false }, running: true });
  render(<FrameGenRow {...props} gameRunning />);
  fireEvent.click(await screen.findByRole("button", { name: "up.fg.hdr" }));
  await waitFor(() => expect(api.setLsfgGame).toHaveBeenCalledWith("1", { ...profile, hdr: false }));
  expect(await screen.findByText("up.lsfg.restart")).toBeTruthy();
});

it("offers the game's HDR once an HDR screen is connected with the page open", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const display = { is_enabled: true, is_hdr_capable: false };
  let changed!: () => void;
  vi.stubGlobal("SystemDisplayManagerStore", { GetState: async () => ({ displays: [display] }) });
  vi.stubGlobal("SteamClient", { System: { DisplayManager: { RegisterForStateChanges: (call: () => void) => { changed = call; return {}; } } } });
  const profile = { name: "Game", multiplier: 2, flow_scale: 0.75, performance: true, model: "lsfg-4.0" };
  api.getLsfgStatus.mockImplementation(async () => ({ ...lsfg({ "1": profile }), hdr_screen: display.is_hdr_capable }));
  api.getMakoStatus.mockResolvedValue(mako());
  const stop = new AbortController();
  try {
    keepLosslessLaunch(stop.signal);
    render(<FrameGenRow {...props} />);
    await screen.findByRole("combobox", { name: "up.lsfg.multiplier" });
    expect(screen.queryByRole("button", { name: "up.fg.hdr" })).toBeNull();
    display.is_hdr_capable = true;
    changed();
    await act(async () => { await vi.advanceTimersByTimeAsync(7000); });
    expect(screen.getByRole("button", { name: "up.fg.hdr" })).toBeTruthy();
  } finally {
    stop.abort();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  }
});

it("keeps the HDR row under the focus after turning HDR back on without an HDR screen", async () => {
  const profile = { name: "Game", multiplier: 2, flow_scale: 0.75, performance: true, model: "lsfg-4.0", hdr: false };
  api.getLsfgStatus.mockResolvedValue(lsfg({ "1": profile }));
  api.getMakoStatus.mockResolvedValue(mako());
  api.setLsfgGame.mockResolvedValue({ env: {}, profile: { ...profile, hdr: undefined } });
  render(<FrameGenRow {...props} />);
  fireEvent.click(await screen.findByRole("button", { name: "up.fg.hdr" }));
  await waitFor(() => expect(api.setLsfgGame).toHaveBeenCalled());
  api.getLsfgStatus.mockResolvedValue(lsfg({ "1": { ...profile, hdr: undefined } }));
  await act(async () => {});
  expect(screen.getByRole("button", { name: "up.fg.hdr" })).toBeTruthy();
});

it("activates before Steam has brought the DLL, whatever another tool left there (PDC-8BEF)", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...lsfg(), installed: false, version: null, dll: null, lsfg4: false });
  api.getMakoStatus.mockResolvedValue(mako());
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg4" } });
  const activate = await screen.findByRole("button", { name: "up.activate:Lossless Scaling 4" }) as HTMLButtonElement;
  expect(activate.disabled).toBe(false);
  fireEvent.click(activate);
  await waitFor(() => expect(flow.prepareVersion).toHaveBeenCalledWith("lsfg4", "1", expect.any(Function)));
});
