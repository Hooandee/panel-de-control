// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
const api = vi.hoisted(() => ({ refreshFrameGenEngine: vi.fn(), getMakoStatus: vi.fn(), getMakoRuntime: vi.fn(), installMako: vi.fn(), dismissMakoNotice: vi.fn(), setMakoGame: vi.fn(), getUpscalerLaunchReceipt: vi.fn(), setUpscalerLaunchReceipt: vi.fn(), managedLaunch: vi.fn(), readAppDetails: vi.fn(), getLsfgStatus: vi.fn(), adoptForeignLsfg: vi.fn(), installLsfg: vi.fn(), setLsfgGame: vi.fn(), restoreForeignLsfg: vi.fn(), confirmLsfgClear: vi.fn() }));
vi.mock("../api", () => api);
vi.mock("../components/ContainedSlider", () => ({ ContainedSlider: () => null }));
vi.mock("./managedLaunch", () => ({ applyManagedLaunch: api.managedLaunch }));
vi.mock("./losslessBranch", () => ({ readLosslessBranch: vi.fn(async () => ({ selected: "lsfg-vk", available: true, supported: true })), switchLosslessBranch: vi.fn() }));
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
  focusFirstIn: vi.fn(),
}));
const flow = vi.hoisted(() => ({ prepareLossless4: vi.fn(), prepareMako4: vi.fn(), moveGamesToLossless4: vi.fn(), moveGamesToLossless3: vi.fn(), moveGamesToMako4: vi.fn(), moveMako4GamesToLossless4: vi.fn() }));
vi.mock("./lossless4", async () => ({ ...(await vi.importActual<object>("./lossless4")), ...flow }));
const makoLeftover = vi.hoisted(() => ({ useMakoLeftover: vi.fn(), showMakoLeftover: vi.fn() }));
vi.mock("./makoLeftover", async () => {
  const actual = await vi.importActual<Record<string, unknown>>("./makoLeftover");
  return { ...actual, useMakoLeftover: (...args: unknown[]) => makoLeftover.useMakoLeftover(...args) ?? (actual.useMakoLeftover as (...a: unknown[]) => unknown)(...args),
    showMakoLeftover: (...args: unknown[]) => makoLeftover.showMakoLeftover(...args) ?? (actual.showMakoLeftover as (...a: unknown[]) => unknown)(...args) };
});
import { FrameGenRow } from "./FrameGenRow";

const props = { appid: "1", liveAppid: 1, isNonSteam: false, gameRunning: false, routes: {}, inputs: {}, optiscaler: { fg: "off" as const, route: "game" as const }, installedRoute: null, gpu: "amd", onOptiscaler: vi.fn() };
const lsfg = (profiles = {}) => ({ installed: true, foreign: false, lossless: true, dll: "/lossless/lsfg-vk.dll", profiles });
const mako = (extra = {}) => ({ installed: true, ready: true, supported: true, reason: null, dll: true, foreign: false, version: "4.6.0", profiles: {},
  v5: { installed: true, ready: true, reason: null, version: "5.9.0" }, lsfg4_games: [], ...extra });

beforeEach(() => {
  api.refreshFrameGenEngine.mockResolvedValue({ state: "current", version: "5.9.0" });
  api.readAppDetails.mockResolvedValue({ launch: "" });
  api.getUpscalerLaunchReceipt.mockResolvedValue(null);
  api.managedLaunch.mockResolvedValue({ ok: true, preserved: { env: [], wrappers: [] } });
  flow.moveGamesToLossless4.mockResolvedValue({ moved: 0, failed: 0 });
  flow.moveGamesToLossless3.mockResolvedValue({ moved: 0, failed: 0 });
  flow.moveGamesToMako4.mockResolvedValue({ moved: 0, failed: 0 });
  flow.moveMako4GamesToLossless4.mockResolvedValue({ moved: 0, failed: 0 });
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
  expect(screen.queryByText(/up\.lsfg4\.(global|mako4|backGlobal)/)).toBeNull();
  expect(screen.getByRole("button", { name: "up.activate:Lossless Scaling 4" })).toBeTruthy();
  expect(flow.prepareLossless4).not.toHaveBeenCalled();
});

it("is not offered without Lossless Scaling or off x86_64", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...lsfg(), lossless: false, dll: null });
  api.getMakoStatus.mockResolvedValue(mako());
  const { unmount } = render(<FrameGenRow {...props} />);
  await screen.findByRole("combobox", { name: "up.fg.title" });
  expect(screen.queryByRole("option", { name: "Lossless Scaling 4" })).toBeNull();
  unmount();
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako({ supported: false }));
  render(<FrameGenRow {...props} />);
  await screen.findByRole("combobox", { name: "up.fg.title" });
  expect(screen.queryByRole("option", { name: "Lossless Scaling 4" })).toBeNull();
});

it("activates in one click: prepares, saves an LSFG 4.0 Mako profile, retires 3.1 here and moves the other games", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ "1": { multiplier: 3, flow_scale: 0.5, performance: true } }));
  api.getMakoStatus.mockResolvedValue(mako());
  api.setMakoGame.mockResolvedValue({ env: { MAKO_PROFILE: "pdc-1" }, wrappers: ["/mako-launch"], profile: { engine: 5, lsfg4: true } });
  api.setLsfgGame.mockResolvedValue({ env: {}, profile: null });
  flow.prepareLossless4.mockImplementation(async (_appid: string, phase: (value: string) => void) => { phase("download"); return { status: mako(), rollback: async () => {} }; });
  flow.moveGamesToLossless4.mockResolvedValue({ moved: 2, failed: 0 });
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg4" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.save:Lossless Scaling 4" }));
  await waitFor(() => expect(flow.moveGamesToLossless4).toHaveBeenCalledOnce());
  expect(flow.prepareLossless4).toHaveBeenCalledWith("1", expect.any(Function), expect.any(AbortSignal));
  expect(api.setMakoGame).toHaveBeenCalledWith("1", expect.objectContaining({ engine: 5, lsfg4: true, multiplier: 3, flow: "performance" }));
  expect(api.setLsfgGame).toHaveBeenCalledWith("1", null);
  expect(props.onOptiscaler).toHaveBeenCalledWith("off", null);
  expect(await screen.findByText("up.lsfg4.moved:2")).toBeTruthy();
});

it("shows Steam's download as the button state and explains a timeout", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako());
  let fail: (error: Error) => void = () => {};
  flow.prepareLossless4.mockImplementation((_appid: string, phase: (value: string) => void) => { phase("download"); return new Promise((_, reject) => { fail = reject; }); });
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg4" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.activate:Lossless Scaling 4" }));
  expect(await screen.findByRole("button", { name: "up.lsfg4.phase.download" })).toBeTruthy();
  fail(new Error("lsfg4_timeout"));
  expect(await screen.findByText("up.lsfg4.timeout")).toBeTruthy();
  expect(api.setMakoGame).not.toHaveBeenCalled();
});

it("shows an active Lossless Scaling 4 game with Lossless controls, no MAKO FG modes", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako({ profiles: { "1": { engine: 5, lsfg4: true, enabled: true, mode: "fixed", multiplier: 2, target_fps: 120, max_multiplier: 3, flow: "balanced", fg_mode: "balanced", performance: false } }, lsfg4_games: ["1"] }));
  render(<FrameGenRow {...props} />);
  await waitFor(() => expect((screen.getByRole("combobox", { name: "up.fg.title" }) as HTMLSelectElement).value).toBe("lsfg4"));
  expect(screen.getByRole("combobox", { name: "up.lsfg.multiplier" })).toBeTruthy();
  expect(screen.queryByRole("combobox", { name: "up.mako.fgMode" })).toBeNull();
  expect(screen.queryByText("up.lsfg.light")).toBeNull();
  expect(screen.getByRole("button", { name: "up.deactivate:Lossless Scaling 4" })).toBeTruthy();
});

it("going back to 3.1 moves the Lossless Scaling 4 games with it", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako({ lsfg4_games: ["20", "30"] }));
  api.setLsfgGame.mockResolvedValue({ env: { LSFGVK_PROFILE: "pdc-1" }, profile: {} });
  flow.moveGamesToLossless3.mockResolvedValue({ moved: 1, failed: 1 });
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.activate:Lossless Scaling 3.1" }));
  await waitFor(() => expect(flow.moveGamesToLossless3).toHaveBeenCalledOnce());
  expect(await screen.findByText("up.lsfg4.someFailed:1")).toBeTruthy();
});

it("says when Mako runs its own model because the DLL lacks LSFG 4.0, instead of asking for a restart", async () => {
  const active = { engine: 5, lsfg4: true, enabled: true, mode: "fixed", multiplier: 2, target_fps: 120, max_multiplier: 3, flow: "balanced", fg_mode: "balanced", performance: false };
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako({ profiles: { "1": active }, lsfg4_games: ["1"] }));
  api.setMakoGame.mockResolvedValue({ env: { MAKO_PROFILE: "pdc-1" }, wrappers: ["/mako-launch"], profile: { ...active, multiplier: 3 } });
  api.getMakoRuntime.mockResolvedValue({ observed: true, lsfg4_fallback: true, pending: {}, launched: { engine: 5, fg_mode: null, lsfg4: true },
    requested: { frame_generation_model: "mako-fg", lsfg_model: "lsfg-4.0", multiplier: 3 }, applied: { frame_generation_model: "mako-fg", lsfg_model: "lsfg-4.0", multiplier: 3 } });
  render(<FrameGenRow {...props} gameRunning />);
  const multiplier = await screen.findByRole("combobox", { name: "up.lsfg.multiplier" });
  vi.useFakeTimers({ shouldAdvanceTime: true });
  fireEvent.change(multiplier, { target: { value: "3" } });
  await vi.advanceTimersByTimeAsync(7000);
  expect(await screen.findByText("up.lsfg4.fallback")).toBeTruthy();
  expect(screen.queryByText("up.mako.restart")).toBeNull();
  vi.useRealTimers();
});

it("activates Mako 4.6 Lossless in one click: the lsfg-vk branch, then this game, then the Lossless Scaling 4 games", async () => {
  const order: string[] = [];
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako({ lsfg4_games: ["20"] }));
  api.setMakoGame.mockImplementation(async (_appid: string, config: unknown) => { order.push("save"); return { env: {}, wrappers: ["/mako-launch"], profile: config }; });
  flow.prepareMako4.mockImplementation(async (_appid: string, phase: (value: string) => void) => { order.push("prepare"); phase("branch3"); return { status: mako({ lsfg4_games: ["20"] }), rollback: async () => {} }; });
  flow.moveGamesToMako4.mockImplementation(async () => { order.push("move"); return { moved: 1, failed: 0 }; });
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  expect(screen.queryByText("up.mako.dllUnsupported")).toBeNull();
  fireEvent.click(await screen.findByRole("button", { name: "up.activate:Mako 4.6 Lossless" }));
  expect(await screen.findByText("up.lsfg4.movedMako4:1")).toBeTruthy();
  expect(order).toEqual(["prepare", "save", "move"]);
  expect(api.setMakoGame).toHaveBeenCalledWith("1", expect.objectContaining({ engine: 4, lsfg4: false }));
});

it("puts the branch back when Mako 4.6 Lossless cannot be saved after preparing", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako({ lsfg4_games: ["20"] }));
  api.setMakoGame.mockRejectedValue(new Error("mako_conflict"));
  const rollback = vi.fn(async () => {});
  flow.prepareMako4.mockResolvedValue({ status: mako(), rollback });
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.activate:Mako 4.6 Lossless" }));
  await waitFor(() => expect(rollback).toHaveBeenCalledOnce());
  expect(flow.moveGamesToMako4).not.toHaveBeenCalled();
});

it("Lossless Scaling 4 also carries the Mako 4.6 Lossless games, counted in one message", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ "20": { multiplier: 2, flow_scale: 0.75, performance: true } }));
  api.getMakoStatus.mockResolvedValue(mako({ profiles: { "30": { engine: 4, enabled: true } }, mako4_games: ["30"] }));
  api.setMakoGame.mockResolvedValue({ env: {}, wrappers: ["/mako-launch"], profile: { engine: 5, lsfg4: true } });
  flow.prepareLossless4.mockResolvedValue({ status: mako({ mako4_games: ["30"] }), rollback: async () => {} });
  flow.moveGamesToLossless4.mockResolvedValue({ moved: 1, failed: 0 });
  flow.moveMako4GamesToLossless4.mockResolvedValue({ moved: 1, failed: 0 });
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg4" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.activate:Lossless Scaling 4" }));
  expect(await screen.findByText("up.lsfg4.moved:2")).toBeTruthy();
  expect(flow.moveMako4GamesToLossless4).toHaveBeenCalledWith(expect.objectContaining({ mako4_games: ["30"] }), "1", null);
});

it("says the other games are back on 3.1, not on a new version", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako({ lsfg4_games: ["20"] }));
  api.setLsfgGame.mockResolvedValue({ env: { LSFGVK_PROFILE: "pdc-1" }, profile: {} });
  flow.moveGamesToLossless3.mockResolvedValue({ moved: 1, failed: 0 });
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.activate:Lossless Scaling 3.1" }));
  expect(await screen.findByText("up.lsfg4.moved3:1")).toBeTruthy();
});


it("puts the branch back when this game cannot be switched after preparing", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg({ "1": { multiplier: 2, flow_scale: 0.75, performance: true } }));
  api.getMakoStatus.mockResolvedValue(mako());
  api.setMakoGame.mockRejectedValue(new Error("mako_conflict"));
  const rollback = vi.fn(async () => {});
  flow.prepareLossless4.mockResolvedValue({ status: mako(), rollback });
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg4" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.save:Lossless Scaling 4" }));
  await waitFor(() => expect(rollback).toHaveBeenCalledOnce());
  expect(flow.moveGamesToLossless4).not.toHaveBeenCalled();
});


it("takes over another plugin's Mako setup with Lossless Scaling 4, not Mako 5", async () => {
  const order: string[] = [];
  const leftover = { leftover: true, clearable: true, clear: vi.fn(async () => { order.push("clear"); }) };
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako());
  api.setMakoGame.mockImplementation(async (_appid: string, config: unknown) => { order.push("save"); return { env: {}, wrappers: [], profile: config }; });
  flow.prepareLossless4.mockImplementation(async () => { order.push("prepare"); return { status: mako(), rollback: async () => {} }; });
  makoLeftover.useMakoLeftover.mockReturnValue(leftover);
  makoLeftover.showMakoLeftover.mockReturnValue(true);
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg4" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.mako.usePanel" }));
  await waitFor(() => expect(api.setMakoGame).toHaveBeenCalled());
  expect(order.slice(0, 3)).toEqual(["prepare", "clear", "save"]);
  expect(api.setMakoGame).toHaveBeenCalledWith("1", expect.objectContaining({ engine: 5, lsfg4: true }));
});

it("says when games that aren't installed kept the other version", async () => {
  api.getLsfgStatus.mockResolvedValue(lsfg());
  api.getMakoStatus.mockResolvedValue(mako({ lsfg4_games: ["20", "30"] }));
  api.setMakoGame.mockResolvedValue({ env: {}, wrappers: ["/mako-launch"], profile: { engine: 4 } });
  flow.prepareMako4.mockResolvedValue({ status: mako(), rollback: async () => {} });
  flow.moveGamesToMako4.mockResolvedValue({ moved: 1, failed: 0, skipped: 1 });
  render(<FrameGenRow {...props} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.activate:Mako 4.6 Lossless" }));
  expect(await screen.findByText("up.lsfg4.skipped:1")).toBeTruthy();
});
