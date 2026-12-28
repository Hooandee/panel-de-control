// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
const api = vi.hoisted(() => ({ refreshFrameGenEngine: vi.fn(), getMakoStatus: vi.fn(), getMakoRuntime: vi.fn(), installMako: vi.fn(), setMakoGame: vi.fn(), getUpscalerLaunchReceipt: vi.fn(), managedLaunch: vi.fn(), readAppDetails: vi.fn(), getLsfgStatus: vi.fn(), adoptForeignLsfg: vi.fn(), installLsfg: vi.fn(), setLsfgGame: vi.fn(), restoreForeignLsfg: vi.fn(), writeLaunchOptions: vi.fn() }));
vi.mock("../api", () => api);
vi.mock("../components/ContainedSlider", () => ({ ContainedSlider: ({ label, value, min, max, step, disabled, onChange }: any) => <input type="range" aria-label={label} value={value} min={min} max={max} step={step} disabled={disabled} onChange={e => onChange(Number(e.target.value))} /> }));
vi.mock("./managedLaunch", () => ({ applyManagedLaunch: api.managedLaunch }));
import { switchLosslessBranch } from "./losslessBranch";
const steam = vi.hoisted(() => ({ branch: "lsfg-vk" }));
vi.mock("./losslessBranch", async () => ({ ...(await vi.importActual<object>("./losslessBranch")),
  readLosslessBranch: vi.fn(async () => ({ selected: steam.branch, available: true, supported: true })), switchLosslessBranch: vi.fn(), watchLosslessBranch: () => () => {} }));
vi.mock("../launch/steamApi", () => ({ readAppDetails: api.readAppDetails, writeLaunchOptions: api.writeLaunchOptions }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
vi.mock("../components/NoticeCard", () => ({ NoticeCard: ({ title, dismissLabel, onDismiss }: any) => <div><span>{title}</span><button onClick={onDismiss}>{dismissLabel}</button></div> }));
vi.mock("../components/ExperimentalBadge", () => ({ ExperimentalBadge: ({ children }: any) => <span>{children}</span> }));
vi.mock("./parts", () => ({
  Note: ({ children }: any) => <div>{children}</div>,
  ActionButton: ({ label, onPress, disabled, busy }: any) => <button disabled={disabled || busy} onClick={onPress}>{label}</button>,
  PickerButton: ({ label, value, options, onChange, disabled }: any) => <select aria-label={label} value={value} disabled={disabled} onChange={e => onChange(e.target.value)}>{options.map((o: any) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>,
  Label: ({ children }: any) => <div>{children}</div>, ListCard: ({ children }: any) => <div>{children}</div>,
  ListRow: ({ label, onPress, disabled }: any) => onPress ? <button onClick={onPress} disabled={disabled}>{label}</button> : <div>{label}</div>, Notice: ({ children }: any) => <div>{children}</div>, Row: ({ children }: any) => <div>{children}</div>,
}));
import { FrameGenRow } from "./FrameGenRow";
import { readFrameGenContext } from "./frameGenContext";
const foreign = { installed: false, foreign: true, lossless: true, dll: "/lossless/lsfg-vk.dll", profiles: {}, foreign_backup: false };
beforeEach(() => {
  api.refreshFrameGenEngine.mockResolvedValue({ state: "current", version: "4.6.0" });
  api.getMakoStatus.mockResolvedValue(null);
  api.readAppDetails.mockResolvedValue({ launch: "" });
  api.getUpscalerLaunchReceipt.mockResolvedValue(null);
  api.managedLaunch.mockResolvedValue({ ok: true, preserved: { env: [], wrappers: [] } });
});
afterEach(() => { cleanup(); vi.resetAllMocks(); });
it.each([null, { multiplier: 3, flow_scale: 0.5, flow_manual: true, performance: false }])("uses saved Lossless settings only on explicit reactivation: %j", async (saved) => {
  api.getLsfgStatus.mockResolvedValue(foreign);
  const onOptiscaler = vi.fn();
  render(<FrameGenRow appid="1" liveAppid={1} isNonSteam={false} gameRunning={false} routes={{}} inputs={{ fsrfg: [] }} optiscaler={{ fg: "off", route: "game" }} installedRoute={null} gpu="amd" onOptiscaler={onOptiscaler} />);
  const select = await screen.findByRole("combobox", { name: "up.fg.title" });
  expect(screen.getByText("up.fg.own")).toBeTruthy();
  expect(screen.queryByText("up.lsfg.foreign")).toBeNull();
  expect(screen.queryByRole("button", { name: "up.lsfg.adopt" })).toBeNull();
  fireEvent.change(select, { target: { value: "lsfg" } });
  await waitFor(() => expect((select as HTMLSelectElement).value).toBe("lsfg"));
  expect(screen.queryByText("up.fg.own")).toBeNull();
  expect(api.adoptForeignLsfg).not.toHaveBeenCalled();
  expect(api.installLsfg).not.toHaveBeenCalled();
  expect(api.setLsfgGame).not.toHaveBeenCalled();
  expect(api.writeLaunchOptions).not.toHaveBeenCalled();
  api.adoptForeignLsfg.mockResolvedValue({ ...foreign, foreign: false, foreign_backup: true });
  api.installLsfg.mockResolvedValue({ ...foreign, installed: true, foreign: false });
  api.setLsfgGame.mockResolvedValue({ env: { LSFGVK_PROFILE: "pdc-1", ENABLE_GAMESCOPE_WSI: "0" } });
  api.writeLaunchOptions.mockReturnValue(true);
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, foreign_backup: true, saved_profiles: saved ? { "1": saved } : {} });
  fireEvent.click(screen.getByRole("button", { name: "up.lsfg.adopt" }));
  await waitFor(() => expect(screen.queryByRole("button", { name: "up.lsfg.adopt" })).toBeNull());
  expect(api.setLsfgGame).not.toHaveBeenCalled();
  fireEvent.click((await screen.findByRole("button", { name: "up.activate" })));
  await waitFor(() => expect(onOptiscaler).toHaveBeenCalledWith("off", null));
  expect(api.adoptForeignLsfg).toHaveBeenCalledOnce();
  expect(api.installLsfg).toHaveBeenCalledOnce();
  expect(api.setLsfgGame).toHaveBeenCalledWith("1", { ...(saved ?? { multiplier: 2, flow_scale: 0.75, flow_manual: false, performance: true }), model: "lsfg-3.1" });
});

it("keeps restoration out of the main controls and renders it through advanced options", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, foreign_backup: true, profiles: { "1": { multiplier: 3, flow_scale: 0.75, performance: false } } });
  const view = (open: boolean) => <FrameGenRow appid="1" liveAppid={1} isNonSteam={false} gameRunning={false} routes={{}} inputs={{}} optiscaler={{ fg: "off", route: "game" }} installedRoute={null} gpu="amd" onOptiscaler={vi.fn()} renderAdvanced={restore => open ? <section aria-label="advanced">{restore}</section> : null} />;
  const { rerender } = render(view(false));
  await screen.findByRole("combobox", { name: "up.lsfg.multiplier" });
  expect(screen.queryByText("up.lsfg.restore")).toBeNull();
  rerender(view(true));
  expect(screen.getByRole("region", { name: "advanced" }).textContent).toContain("up.lsfg.restore");
  expect(api.restoreForeignLsfg).not.toHaveBeenCalled();
});

it("offers to manage Lossless again when another tool rewrote it over an earlier backup", async () => {
  const locked = { ...foreign, foreign_backup: true, saved_profiles: { "1": { multiplier: 2, flow_scale: 0.75, performance: true } } };
  api.getLsfgStatus.mockResolvedValue(locked);
  api.adoptForeignLsfg.mockResolvedValue({ ...locked, installed: true, foreign: false });
  render(<FrameGenRow appid="1" liveAppid={1} isNonSteam={false} gameRunning={false} routes={{}} inputs={{}} optiscaler={{ fg: "off", route: "game" }} installedRoute={null} gpu="amd" onOptiscaler={vi.fn()} renderAdvanced={restore => <section aria-label="advanced">{restore}</section>} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg" } });
  const adopt = await screen.findByRole("button", { name: "up.lsfg.adopt" });
  expect(screen.getByText("up.lsfg.restore")).toBeTruthy();
  api.getLsfgStatus.mockResolvedValue({ ...locked, installed: true, foreign: false });
  fireEvent.click(adopt);
  expect(await screen.findByRole("button", { name: "up.activate" })).toBeTruthy();
  expect(api.adoptForeignLsfg).toHaveBeenCalledOnce();
});

it("retains advanced options when there are no frame generation controls", () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, lossless: false, dll: null });
  render(<FrameGenRow appid="1" liveAppid={1} isNonSteam={false} gameRunning={false} routes={{}} inputs={{}} optiscaler={{ fg: "off", route: "game" }} installedRoute={null} gpu="amd" onOptiscaler={vi.fn()} renderAdvanced={() => <div>advanced options</div>} />);
  expect(screen.getByText("advanced options")).toBeTruthy();
});

const baseProps = { appid: "1", liveAppid: 1, isNonSteam: false, gameRunning: false, routes: {}, inputs: {}, optiscaler: { fg: "off" as const, route: "game" as const }, installedRoute: null, gpu: "amd" };
it("offers XeMFG multiplier on Intel XeFG and applies the chosen value", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, lossless: false, dll: null });
  const apply = vi.fn(async () => {});
  const routes = { game: { input: "fsrfg", output: "xefg" } };
  const props = { ...baseProps, routes, optiscaler: { fg: "on" as const, route: "game" as const }, installedRoute: "game" as const };
  const { rerender } = render(<FrameGenRow {...props} gpu="intel" xemfgAvailable fgMultiplier={2} onOptiscaler={vi.fn()} onApplyMultiplier={apply} />);
  const picker = await screen.findByRole("combobox", { name: "up.lsfg.multiplier" });
  fireEvent.change(picker, { target: { value: "3" } });
  await waitFor(() => expect(apply).toHaveBeenCalledWith(3));
  expect(screen.getByText("up.fg.xemfg.arcOnly")).toBeTruthy();
  rerender(<FrameGenRow {...props} gpu="rdna3" xemfgAvailable fgMultiplier={3} onOptiscaler={vi.fn()} />);
  expect(screen.queryByRole("combobox", { name: "up.lsfg.multiplier" })).toBeNull();
  rerender(<FrameGenRow {...props} gpu="intel" fgMultiplier={3} onOptiscaler={vi.fn()} />);
  expect(screen.queryByRole("combobox", { name: "up.lsfg.multiplier" })).toBeNull();
});
it("keeps the previous multiplier when an installed XeMFG route rejects the change", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, lossless: false, dll: null });
  const draft = vi.fn();
  const apply = vi.fn().mockRejectedValue(new Error("configure_failed"));
  render(<FrameGenRow {...baseProps} gpu="intel" xemfgAvailable routes={{ game: { output: "xefg" } }}
    optiscaler={{ fg: "on", route: "game" }} installedRoute="game" fgMultiplier={2}
    onOptiscaler={vi.fn()} onMultiplier={draft} onApplyMultiplier={apply} />);
  const picker = await screen.findByRole("combobox", { name: "up.lsfg.multiplier" }) as HTMLSelectElement;
  fireEvent.change(picker, { target: { value: "4" } });
  await screen.findByText("up.error.generic");
  expect(apply).toHaveBeenCalledWith(4);
  expect(draft).not.toHaveBeenCalled();
  expect(picker.value).toBe("2");
});
it("keeps XeMFG selectable when the Intel game also has FSR frame generation", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, lossless: false, dll: null });
  render(<FrameGenRow {...baseProps} gpu="intel" xemfgAvailable routes={{ game: { input: "fsrfg", output: "xefg" } }} inputs={{ fsrfg: [] }} onOptiscaler={vi.fn()} />);
  const select = await screen.findByRole("combobox", { name: "up.fg.title" });
  fireEvent.change(select, { target: { value: "game" } });
  expect(await screen.findByRole("combobox", { name: "up.lsfg.multiplier" })).toBeTruthy();
});
it("only activates managed Lossless after pressing Activate", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, installed: true, foreign: false });
  api.setLsfgGame.mockResolvedValue({ env: {} });
  api.writeLaunchOptions.mockReturnValue(true);
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg" } });
  expect(api.setLsfgGame).not.toHaveBeenCalled();
  expect(api.installLsfg).not.toHaveBeenCalled();
  fireEvent.click((await screen.findByRole("button", { name: "up.activate" })));
  await waitFor(() => expect(api.setLsfgGame).toHaveBeenCalledOnce());
});
const lsfgProfile = (extra: object) => ({ multiplier: 3, flow_scale: 0.75, performance: false, ...extra });
const withLsfg = (profile: object) => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, installed: true, foreign: false, profiles: { "1": profile } });
  api.setLsfgGame.mockResolvedValue({ env: { LSFGVK_PROFILE: "pdc-1" } });
  api.writeLaunchOptions.mockReturnValue(true);
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
};
const flowPicker = () => screen.findByRole("combobox", { name: "up.lsfg.flow" }) as Promise<HTMLSelectElement>;
it("shows a saved preset value as that preset, without the slider", async () => {
  withLsfg(lsfgProfile({ flow_scale: 0.5 }));
  expect((await flowPicker()).value).toBe("performance");
  expect(screen.queryByRole("slider", { name: "up.lsfg.flowScale" })).toBeNull();
});
it("shows any other saved value as Manual with that value on the slider", async () => {
  withLsfg(lsfgProfile({ flow_scale: 0.65 }));
  expect((await flowPicker()).value).toBe("manual");
  expect((screen.getByRole("slider", { name: "up.lsfg.flowScale" }) as HTMLInputElement).value).toBe("65");
});
it("applies a preset's value and keeps the last manual one", async () => {
  withLsfg(lsfgProfile({ flow_scale: 0.6, flow_manual: true, manual_scale: 0.6 }));
  fireEvent.change(await flowPicker(), { target: { value: "quality" } });
  await waitFor(() => expect(api.setLsfgGame).toHaveBeenCalledWith("1", lsfgProfile({ flow_scale: 1, flow_manual: false, manual_scale: 0.6 })));
});
it("returns to the last manual value when Manual is chosen again", async () => {
  withLsfg(lsfgProfile({ flow_scale: 1, flow_manual: false, manual_scale: 0.6 }));
  fireEvent.change(await flowPicker(), { target: { value: "manual" } });
  await waitFor(() => expect(api.setLsfgGame).toHaveBeenCalledWith("1", lsfgProfile({ flow_scale: 0.6, flow_manual: true, manual_scale: 0.6 })));
});
it("saves the slider value as the manual one with the rest of the Lossless profile", async () => {
  withLsfg(lsfgProfile({ flow_scale: 0.65, flow_manual: true }));
  const slider = await screen.findByRole("slider", { name: "up.lsfg.flowScale" });
  // Blocked while the engine's version is being checked.
  await waitFor(() => expect(api.refreshFrameGenEngine).toHaveBeenCalled());
  await waitFor(() => expect((slider as HTMLInputElement).disabled).toBe(false));
  vi.useFakeTimers();
  try {
    fireEvent.change(slider, { target: { value: "55" } });
    fireEvent.change(slider, { target: { value: "40" } });
    expect(api.setLsfgGame).not.toHaveBeenCalled();
    await act(async () => { await vi.runOnlyPendingTimersAsync(); });
    expect(api.setLsfgGame).toHaveBeenCalledExactlyOnceWith("1", lsfgProfile({ flow_scale: 0.4, flow_manual: true, manual_scale: 0.4 }));
  } finally {
    vi.useRealTimers();
  }
});
it("deactivates an active Lossless profile explicitly", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, installed: true, foreign: false, profiles: { "1": { multiplier: 2, flow_scale: 0.75, performance: true } } });
  api.setLsfgGame.mockResolvedValue({ env: {} });
  api.writeLaunchOptions.mockReturnValue(true);
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: "up.deactivate" }));
  await waitFor(() => expect(api.setLsfgGame).toHaveBeenCalledWith("1", null));
});
it("keeps selecting an OptiScaler route separate from committing it", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  const draft = vi.fn(), apply = vi.fn().mockResolvedValue(undefined);
  render(<FrameGenRow {...baseProps} routes={{ optiscaler: {} }} onOptiscaler={draft} onApplyOptiscaler={apply} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "optiscaler" } });
  expect(draft).toHaveBeenCalledWith("on", "optiscaler");
  expect(apply).not.toHaveBeenCalled();
  fireEvent.click((await screen.findByRole("button", { name: "up.activate" })));
  await waitFor(() => expect(apply).toHaveBeenCalledExactlyOnceWith("on", "optiscaler", null));
});

it("blocks OptiScaler commits without blocking Lossless activation", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, installed: true, foreign: false });
  api.setLsfgGame.mockResolvedValue({ env: {} });
  api.writeLaunchOptions.mockReturnValue(true);
  const apply = vi.fn();
  render(<FrameGenRow {...baseProps} routes={{ optiscaler: {} }} onOptiscaler={vi.fn()} onApplyOptiscaler={apply} optiscalerDisabled />);
  const select = await screen.findByRole("combobox", { name: "up.fg.title" });
  fireEvent.change(select, { target: { value: "optiscaler" } });
  expect(((await screen.findByRole("button", { name: "up.activate" })) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(select, { target: { value: "lsfg" } });
  fireEvent.click((await screen.findByRole("button", { name: "up.activate" })));
  await waitFor(() => expect(api.setLsfgGame).toHaveBeenCalledOnce());
  expect(apply).not.toHaveBeenCalled();
});

it("shows a failed OptiScaler commit in the frame generation section", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  render(<FrameGenRow {...baseProps} routes={{ optiscaler: {} }} onOptiscaler={vi.fn()} onApplyOptiscaler={vi.fn().mockRejectedValue(new Error("failed"))} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "optiscaler" } });
  fireEvent.click((await screen.findByRole("button", { name: "up.activate" })));
  expect(await screen.findByText("up.error.generic")).toBeTruthy();
});

const makoReady = { dll_compatible: true, supported: true, installed: true, dll: true, ready: true, foreign: false, profiles: {} };
it("applies and removes a Mako visual effect through the game profile and launch options", async () => {
  const saved = { enabled: true, engine: 5 as const, mode: "fixed" as const, multiplier: 2 as const,
    target_fps: 120, max_multiplier: 3 as const, flow: "balanced" as const, performance: false,
    shaders_enabled: false, shader_effect: "vibrance" as const };
  let state = { ...makoReady, v5: { installed: true, ready: true, shaders_ready: false, reason: null, version: "5.5.0" }, profiles: { "1": saved } };
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockImplementation(async () => state);
  api.installMako.mockImplementation(async () => { state = { ...state, v5: { ...state.v5, shaders_ready: true } }; return state; });
  api.setMakoGame.mockImplementation(async (_appid, patch) => {
    state = { ...state, profiles: { "1": { ...state.profiles["1"], ...patch } } };
    return { env: patch.shaders_enabled ? { ENABLE_VKBASALT: "1", VKBASALT_CONFIG_FILE: "/h/mako/1/vkBasalt.conf" } : {},
      wrappers: ["/h/mako/5/bin/mako-launch"], profile: state.profiles["1"] };
  });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: "up.mako.shaders" }));
  await waitFor(() => expect(api.setMakoGame).toHaveBeenLastCalledWith("1", expect.objectContaining({ shaders_enabled: true, shader_effect: "vibrance" })));
  expect(api.installMako).toHaveBeenCalledWith(5);
  expect(api.managedLaunch).toHaveBeenCalledWith("1", 1, "mako", expect.objectContaining({ env: expect.objectContaining({ ENABLE_VKBASALT: "1" }) }), expect.anything());
  fireEvent.change(await screen.findByRole("combobox", { name: "up.mako.shaders.effect" }), { target: { value: "sepia" } });
  await waitFor(() => expect(api.setMakoGame).toHaveBeenLastCalledWith("1", expect.objectContaining({ shaders_enabled: true, shader_effect: "sepia" })));
  fireEvent.click(screen.getByRole("button", { name: "up.mako.shaders" }));
  await waitFor(() => expect(api.setMakoGame).toHaveBeenLastCalledWith("1", expect.objectContaining({ shaders_enabled: false, shader_effect: "sepia" })));
  expect(api.managedLaunch).toHaveBeenLastCalledWith("1", 1, "mako", expect.objectContaining({ env: {} }), expect.anything());
});
it("stages Mako then configures it and its owned launcher on explicit activation", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue(makoReady);
  api.setMakoGame.mockResolvedValue({ env: { MAKO_CONFIG: "/config/mako/1.toml" }, wrappers: ["/private/mako-launch"] });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  await screen.findByRole("option", { name: "Mako 4 Lossless" });
  fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  expect(api.setMakoGame).not.toHaveBeenCalled();
  fireEvent.click((await screen.findByRole("button", { name: "up.activate" })));
  await waitFor(() => expect(api.managedLaunch).toHaveBeenCalledWith("1", 1, "mako", { env: { MAKO_CONFIG: "/config/mako/1.toml" }, wrappers: ["/private/mako-launch"] }, { isNonSteam: false, requireComplete: true, restoreMissing: true, consent: null, restoring: false }));
});
it("activates Mako 5 with its own model and no Lossless.dll", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue({ ...makoReady, dll: false, v5: { installed: false, ready: false, reason: "mako_not_installed", version: null } });
  api.installMako.mockResolvedValue({ ...makoReady, dll: false, v5: { installed: true, ready: true, reason: null, version: "5.0.0" } });
  api.setMakoGame.mockResolvedValue({ env: { MAKO_CONFIG: "/config/mako/1.toml" }, wrappers: ["/private/mako5-launch"], profile: {} });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  await screen.findByRole("option", { name: "Mako 5" });
  fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako5" } });
  expect(screen.queryByText("up.mako.requirement")).toBeNull();
  fireEvent.click((await screen.findByRole("button", { name: "up.activate" })));
  await waitFor(() => expect(api.installMako).toHaveBeenCalledWith(5));
  await waitFor(() => expect(api.setMakoGame).toHaveBeenCalledWith("1", expect.objectContaining({ engine: 5, fg_mode: "balanced", performance: false })));
});
it("names the installed Mako versions in the dropdown", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue({ ...makoReady, version: "4.6.0", v5: { installed: true, ready: true, reason: null, version: "5.5.0" } });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  await screen.findByRole("option", { name: "Mako 5.5" });
  expect(screen.getByRole("option", { name: "Mako 4.6 Lossless" })).toBeTruthy();
});
it("replaces another tool's Mako setup with Panel's in one step, with a single notice", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue(makoReady);
  api.readAppDetails.mockResolvedValue({ launch: "MAKO_PROFILE=custom ~/.local/bin/mako-run %command% -dx11" });
  api.writeLaunchOptions.mockImplementation((_appid: number, value: string) => { api.readAppDetails.mockResolvedValue({ launch: value }); return true; });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  await screen.findByRole("option", { name: "Mako 4 Lossless" });
  fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  expect(await screen.findByText("up.mako.foreign")).toBeTruthy();
  expect(screen.getAllByText(/up\.mako\.foreign/)).toHaveLength(1);
  expect(screen.queryByRole("button", { name: "up.activate" })).toBeNull();
  expect(api.setMakoGame).not.toHaveBeenCalled();
  api.setMakoGame.mockResolvedValue({ env: { MAKO_PROFILE: "pdc-1" }, wrappers: ["/p/bin/mako-launch"], profile: {} });
  fireEvent.click(screen.getByRole("button", { name: "up.mako.usePanel" }));
  await waitFor(() => expect(api.writeLaunchOptions).toHaveBeenCalledWith(1, "%command% -dx11", false, true));
  await waitFor(() => expect(api.managedLaunch).toHaveBeenCalled());
  const [patch] = api.setMakoGame.mock.calls[0].slice(1);
  expect(patch.hdr).toBeUndefined();
  expect(api.managedLaunch.mock.calls[0][3]).toEqual({ env: { MAKO_PROFILE: "pdc-1" }, wrappers: ["/p/bin/mako-launch"] });
});
it("keeps the other plugin's setup and its notice when Mako cannot be installed", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue({ ...makoReady, installed: false });
  api.installMako.mockRejectedValue(new Error("download"));
  api.readAppDetails.mockResolvedValue({ launch: "~/.local/bin/mako-run %command%" });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  await screen.findByRole("option", { name: "Mako 4 Lossless" });
  fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.mako.usePanel" }));
  expect(await screen.findByText("up.engine.failed")).toBeTruthy();
  expect(api.writeLaunchOptions).not.toHaveBeenCalled();
  expect(screen.getByText(/up\.mako\.foreign/)).toBeTruthy();
});
it("says the HDR comes from the other plugin in the same notice", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue({ ...makoReady, foreign_hdr: true });
  api.readAppDetails.mockResolvedValue({ launch: "~/.local/bin/mako-run %command%" });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  await screen.findByRole("option", { name: "Mako 4 Lossless" });
  fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  expect((await screen.findByText(/up\.mako\.foreign/)).textContent).toBe("up.mako.foreign up.mako.foreignHdr");
  expect(screen.getAllByText(/up\.mako\.foreign/)).toHaveLength(1);
});
it("offers Panel's Mako instead of the other plugin's HDR wrapper without picking Mako first", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue({ ...makoReady, foreign_hdr: true });
  api.readAppDetails.mockResolvedValue({ launch: "~/.local/bin/mako-run %command%" });
  api.writeLaunchOptions.mockImplementation((_appid: number, value: string) => { api.readAppDetails.mockResolvedValue({ launch: value }); return true; });
  api.setMakoGame.mockResolvedValue({ env: {}, wrappers: ["/p/bin/mako-launch"], profile: {} });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: "up.mako.usePanel" }));
  await waitFor(() => expect(api.writeLaunchOptions).toHaveBeenCalledWith(1, "", false, true));
  await waitFor(() => expect(api.setMakoGame).toHaveBeenCalledWith("1", expect.objectContaining({ enabled: true, engine: 4 })));
});
const hdrProfile = { enabled: true, engine: 4, mode: "fixed", multiplier: 2, target_fps: 120, max_multiplier: 3, flow: "balanced", performance: true, hdr: false };
it("shows the HDR option only while the screen in use has HDR", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue({ ...makoReady, display_hdr: true, profiles: { "1": hdrProfile } });
  const { unmount } = render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  expect(await screen.findByText("up.mako.hdr")).toBeTruthy();
  unmount();
  api.getMakoStatus.mockResolvedValue({ ...makoReady, display_hdr: false, profiles: { "1": { ...hdrProfile, hdr: true } } });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  await screen.findByText("up.lsfg.light");
  expect(screen.queryByText("up.mako.hdr")).toBeNull();
});
it("rolls back Mako configuration when launch composition fails", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue(makoReady);
  api.setMakoGame.mockResolvedValue({ env: {}, wrappers: [] });
  api.managedLaunch.mockResolvedValue({ ok: false, preserved: { env: [], wrappers: [] } });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  await screen.findByRole("option", { name: "Mako 4 Lossless" });
  fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  fireEvent.click((await screen.findByRole("button", { name: "up.activate" })));
  expect(await screen.findByText("up.lsfg.launchFailed")).toBeTruthy();
  expect(api.setMakoGame).toHaveBeenLastCalledWith("1", null);
});

it("retires newly configured Mako when the previous generator cannot be disabled", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, profiles: { "1": { multiplier: 2, flow_scale: 0.75, performance: true } } });
  api.getMakoStatus.mockResolvedValue(makoReady);
  api.setMakoGame.mockResolvedValue({ env: {}, wrappers: [] });
  api.setLsfgGame.mockRejectedValue(new Error("disk"));
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  await screen.findByRole("option", { name: "Mako 4 Lossless" });
  fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  const button = await screen.findByRole("button", { name: "up.save" });
  const reads = api.getLsfgStatus.mock.calls.length;
  fireEvent.click(button);
  expect(await screen.findByText("up.error.generic")).toBeTruthy();
  expect(api.setMakoGame).toHaveBeenLastCalledWith("1", null);
  await waitFor(() => expect(api.getLsfgStatus.mock.calls.length).toBeGreaterThan(reads));
});

it("explains ambiguous shortcuts and prevents claiming another entry's Mako settings", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue({ ...makoReady, ready: false, reason: "mako_identity_ambiguous" });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  await screen.findByRole("option", { name: "Mako 4 Lossless" });
  fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  expect(screen.getByText("up.mako.identity")).toBeTruthy();
  expect(((await screen.findByRole("button", { name: "up.activate" })) as HTMLButtonElement).disabled).toBe(true);
  expect(api.setMakoGame).not.toHaveBeenCalled();
});

it("shows activating while the Mako engine download is pending and clears it on failure", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue({ ...makoReady, installed: false });
  let fail!: (error: Error) => void;
  api.installMako.mockReturnValue(new Promise((_resolve, reject) => { fail = reject; }));
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  await screen.findByRole("option", { name: "Mako 4 Lossless" });
  fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  fireEvent.click((await screen.findByRole("button", { name: "up.activate" })));
  expect(await screen.findByRole("button", { name: "up.activating" })).toBeTruthy();
  fail(new Error("download_failed"));
  expect(await screen.findByText("up.error.generic")).toBeTruthy();
  await waitFor(() => expect(screen.queryByRole("button", { name: "up.activating" })).toBeNull());
});

const installedMako = { installed: true, supported: true, ready: true, dll: true, reason: null, version: "4.6.0", profiles: {} };
it("checks on selection and updates an installed engine before allowing activation", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue(installedMako);
  let finish!: (value: any) => void;
  api.refreshFrameGenEngine.mockResolvedValueOnce({ state: "available", version: "4.6.0", available: "4.6.1" })
    .mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }));
  render(<FrameGenRow appid="1" liveAppid={1} isNonSteam={false} gameRunning={false} routes={{}} inputs={{}} optiscaler={{ fg: "off", route: "game" }} installedRoute={null} gpu="amd" onOptiscaler={vi.fn()} />);
  await screen.findByRole("option", { name: "Mako 4.6 Lossless" });
  fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  expect(await screen.findByRole("button", { name: "up.engine.updating" })).toHaveProperty("disabled", true);
  expect(api.refreshFrameGenEngine.mock.calls).toEqual([["mako", false], ["mako", true]]);
  finish({ state: "updated", version: "4.6.1" });
  expect(await screen.findByRole("button", { name: "up.activate" })).toHaveProperty("disabled", false);
  expect(api.setMakoGame).not.toHaveBeenCalled();
});
it("keeps the installed engine usable after an offline update check", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue(installedMako);
  api.refreshFrameGenEngine.mockResolvedValue({ state: "failed", version: "4.6.0" });
  render(<FrameGenRow appid="1" liveAppid={1} isNonSteam={false} gameRunning={false} routes={{}} inputs={{}} optiscaler={{ fg: "off", route: "game" }} installedRoute={null} gpu="amd" onOptiscaler={vi.fn()} />);
  await screen.findByRole("option", { name: "Mako 4.6 Lossless" });
  fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  expect(await screen.findByText("up.engine.failed")).toBeTruthy();
  expect(await screen.findByRole("button", { name: "up.activate" })).toHaveProperty("disabled", false);
  expect(api.installMako).not.toHaveBeenCalled();
});
const v5Props = { appid: "1", liveAppid: 1, isNonSteam: false, gameRunning: false, routes: {}, inputs: {}, optiscaler: { fg: "off", route: "game" }, installedRoute: null, gpu: "amd" } as const;
const installedV5 = { ...installedMako, installed: false, v5: { installed: true, ready: true, reason: null, version: "5.0.0" } };
it("offers a manual engine update when a newer build is available and applies it on press", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValueOnce(installedV5).mockResolvedValue({ ...installedV5, v5: { ...installedV5.v5, version: "5.5.0" } });
  api.refreshFrameGenEngine.mockResolvedValueOnce({ state: "available", version: "5.0.0", available: "5.5.0" })
    .mockResolvedValueOnce({ state: "deferred", version: "5.0.0", available: "5.5.0", blocker: "in_use:mako-fg-host" })
    .mockResolvedValueOnce({ state: "updated", version: "5.5.0" });
  render(<FrameGenRow {...v5Props} onOptiscaler={vi.fn()} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako5" } });
  expect(await screen.findByText("up.engine.busy")).toBeTruthy();
  fireEvent.click(await screen.findByRole("button", { name: "up.engine.update" }));
  const downloading = await screen.findByRole("button", { name: "up.engine.downloading" });
  expect(downloading).toBeTruthy();
  expect(screen.queryByRole("button", { name: "up.engine.updating" })).toBeNull();
  await waitFor(() => expect(screen.queryByRole("button", { name: "up.engine.update" })).toBeNull());
  expect(api.refreshFrameGenEngine.mock.calls[api.refreshFrameGenEngine.mock.calls.length - 1]).toEqual(["mako5", true]);
  expect(screen.queryByText("up.engine.busy")).toBeNull();
});
it.each([
  [{ state: "deferred", blocker: "game_running" }, "up.engine.gameRunning"],
  [{ state: "deferred", blocker: "proc_unreadable" }, "up.engine.failed"],
  [{ state: "failed", code: "engine_network", available: "5.5.0" }, "up.engine.updateFailed"],
  [{ state: "failed", code: "engine_check_failed", available: "5.5.0" }, "up.engine.failed"],
  [{ state: "failed", code: "engine_checksum", available: "5.5.0" }, "up.engine.failed"],
] as const)("maps %j to %s", async (result, key) => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue(installedV5);
  api.refreshFrameGenEngine.mockResolvedValueOnce({ state: "available", version: "5.0.0", available: "5.5.0" })
    .mockResolvedValueOnce({ version: "5.0.0", ...result });
  render(<FrameGenRow {...v5Props} onOptiscaler={vi.fn()} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako5" } });
  expect(await screen.findByText(key)).toBeTruthy();
});
it("publishes the row to the report as keys and versions, never as text", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue(installedV5);
  api.refreshFrameGenEngine.mockResolvedValueOnce({ state: "available", version: "5.0.0", available: "5.5.0" })
    .mockResolvedValueOnce({ version: "5.0.0", state: "failed", code: "engine_network", available: "5.5.0" });
  render(<FrameGenRow {...v5Props} onOptiscaler={vi.fn()} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako5" } });
  await screen.findByText("up.engine.updateFailed");
  await waitFor(() => expect(readFrameGenContext().frame_gen_row).toEqual({
    observed_at: expect.any(Number), appid: 1, engine: "mako5", label: "Mako 5.0", installed: "5.0.0", available: "5.5.0",
    phase: null, message: "up.engine.updateFailed", foreign_notice: false, anr_offered: false,
  }));
  cleanup();
  expect(readFrameGenContext()).toEqual({});
});
it("treats a current result on manual update as updated: reloads and drops the button", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue(installedV5);
  api.refreshFrameGenEngine.mockResolvedValueOnce({ state: "available", version: "5.0.0", available: "5.5.0" })
    .mockResolvedValueOnce({ state: "deferred", version: "5.0.0", available: "5.5.0", blocker: "in_use:x" })
    .mockResolvedValueOnce({ state: "current", version: "5.5.0" });
  render(<FrameGenRow {...v5Props} onOptiscaler={vi.fn()} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako5" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.engine.update" }));
  await waitFor(() => expect(screen.queryByRole("button", { name: "up.engine.update" })).toBeNull());
  expect(screen.queryByText("up.engine.updateFailed")).toBeNull();
  expect(api.getMakoStatus.mock.calls.length).toBeGreaterThan(1);
});
it("does not report a download failure when the reload after an update fails", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue(installedV5);
  api.refreshFrameGenEngine.mockResolvedValueOnce({ state: "available", version: "5.0.0", available: "5.5.0" })
    .mockResolvedValueOnce({ state: "deferred", version: "5.0.0", available: "5.5.0", blocker: "in_use:x" })
    .mockResolvedValueOnce({ state: "updated", version: "5.5.0" });
  render(<FrameGenRow {...v5Props} onOptiscaler={vi.fn()} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako5" } });
  const button = await screen.findByRole("button", { name: "up.engine.update" });
  api.getMakoStatus.mockRejectedValue(new Error("rpc"));
  fireEvent.click(button);
  await waitFor(() => expect(screen.queryByRole("button", { name: "up.engine.update" })).toBeNull());
  expect(await screen.findByText("up.engine.failed")).toBeTruthy();
  expect(screen.queryByText("up.engine.updateFailed")).toBeNull();
});
it("skips the 30 s recheck tick while the update button is working", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
    api.getMakoStatus.mockResolvedValue(installedV5);
    let finish!: (value: any) => void;
    api.refreshFrameGenEngine.mockResolvedValueOnce({ state: "available", version: "5.0.0", available: "5.5.0" })
      .mockResolvedValueOnce({ state: "deferred", version: "5.0.0", available: "5.5.0", blocker: "in_use:x" })
      .mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }));
    render(<FrameGenRow {...v5Props} onOptiscaler={vi.fn()} />);
    fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako5" } });
    fireEvent.click(await screen.findByRole("button", { name: "up.engine.update" }));
    await screen.findByRole("button", { name: "up.engine.downloading" });
    const calls = api.refreshFrameGenEngine.mock.calls.length;
    await vi.advanceTimersByTimeAsync(31000);
    expect(api.refreshFrameGenEngine.mock.calls.length).toBe(calls);
    expect(screen.getByRole("button", { name: "up.engine.downloading" })).toBeTruthy();
    finish({ state: "updated", version: "5.5.0" });
  } finally {
    vi.useRealTimers();
  }
});
it("hides the engine update button when the installed engine is current", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue(installedV5);
  api.refreshFrameGenEngine.mockResolvedValue({ state: "current", version: "5.5.0" });
  render(<FrameGenRow {...v5Props} onOptiscaler={vi.fn()} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako5" } });
  expect(await screen.findByRole("button", { name: "up.activate" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "up.engine.update" })).toBeNull();
});

it("defers a shared motor update when another game is running", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, installed: true });
  api.refreshFrameGenEngine.mockResolvedValueOnce({ state: "available", version: "2.0.0", available: "2.0.1" })
    .mockResolvedValueOnce({ state: "deferred", version: "2.0.0" });
  render(<FrameGenRow appid="1" liveAppid={1} isNonSteam={false} gameRunning={false} routes={{}} inputs={{}} optiscaler={{ fg: "off", route: "game" }} installedRoute={null} gpu="amd" onOptiscaler={vi.fn()} />);
  const picker = await screen.findByRole("combobox", { name: "up.fg.title" });
  fireEvent.change(picker, { target: { value: "lsfg" } });
  expect(await screen.findByText("up.engine.deferred")).toBeTruthy();
  expect(api.refreshFrameGenEngine).toHaveBeenCalledWith("lsfg", true);
  expect(api.setLsfgGame).not.toHaveBeenCalled();
});


it("keeps the newly created Mako profile while its launch write is pending", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue(makoReady);
  api.setMakoGame.mockResolvedValue({ env: {}, wrappers: [] });
  api.managedLaunch.mockResolvedValue({ ok: false, pending: true, preserved: { env: [], wrappers: [] } });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  await screen.findByRole("option", { name: "Mako 4 Lossless" });
  fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
  fireEvent.click(await screen.findByRole("button", { name: "up.activate" }));
  expect(await screen.findByText("up.lsfg.launchFailed")).toBeTruthy();
  expect(api.setMakoGame).toHaveBeenCalledTimes(1);
  expect(api.setMakoGame).not.toHaveBeenCalledWith("1", null);
});

it("restores the previous Mako profile when removing its launcher is pending", async () => {
  const profile = { mode: "fixed", multiplier: 2, target_fps: 120, max_multiplier: 3, flow: "balanced", performance: true };
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockResolvedValue({ ...makoReady, profiles: { "1": profile } });
  api.setMakoGame.mockResolvedValue({ env: {}, wrappers: [] });
  api.managedLaunch.mockResolvedValue({ ok: false, pending: true, preserved: { env: [], wrappers: [] } });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: "up.deactivate" }));
  expect(await screen.findByText("up.lsfg.launchFailed")).toBeTruthy();
  expect(api.setMakoGame).toHaveBeenLastCalledWith("1", profile);
});

it("does not show spatial-only Mako as active frame generation", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, profiles: {} });
  api.getMakoStatus.mockResolvedValue({ supported: true, installed: true, dll: false, profiles: { "1": {
    enabled: false, scaling_enabled: true, scaling_factor: 1.5, scaling_sharpness: 0.8,
    mode: "fixed", multiplier: 2, target_fps: 120, max_multiplier: 3, flow: "balanced", performance: true,
  } } });
  render(<FrameGenRow appid="1" liveAppid={1} isNonSteam={false} gameRunning={false} routes={{}} inputs={{}} optiscaler={{ fg: "off", route: "game" }} installedRoute={null} gpu="amd" onOptiscaler={vi.fn()} />);
  await waitFor(() => expect((screen.getByRole("combobox", { name: "up.fg.title" }) as HTMLSelectElement).value).toBe("off"));
  expect(api.setMakoGame).not.toHaveBeenCalled();
});

describe("Lossless Scaling next to Mako's scaling", () => {
  const scaling = { enabled: false, scaling_enabled: true, scaling_factor: 1.5, scaling_sharpness: 0.8, engine: 4, mode: "fixed", multiplier: 2, target_fps: 120, max_multiplier: 3, flow: "balanced", performance: true };
  const show = (blocked: string[], gameRunning = false) => {
    api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, installed: true, profiles: { "1": { multiplier: 2, flow_scale: 0.75, performance: true } } });
    api.getMakoStatus.mockResolvedValue({ supported: true, installed: true, dll: true, profiles: { "1": scaling }, lossless_blocked: blocked });
    api.setMakoGame.mockResolvedValue({ env: { MAKO_CONFIG: "x" }, wrappers: ["w"], profile: scaling });
    api.managedLaunch.mockResolvedValue({ ok: true, preserved: { env: [], wrappers: [] } });
    render(<FrameGenRow {...baseProps} gameRunning={gameRunning} onOptiscaler={vi.fn()} />);
  };

  it("warns and leaves a game that already lets both run alone", async () => {
    show([]);
    expect(await screen.findByText("up.lsfg.makoScaling")).toBeTruthy();
    expect(api.setMakoGame).not.toHaveBeenCalled();
  });

  it("saves Mako again when its launch options still shut Lossless Scaling out", async () => {
    show(["1"]);
    await waitFor(() => expect(api.setMakoGame).toHaveBeenCalledWith("1", { scaling_enabled: true }));
    expect(api.setMakoGame).toHaveBeenCalledOnce();
  });

  it("does not touch the launch options while the game runs", async () => {
    show(["1"], true);
    expect(await screen.findByText("up.lsfg.makoScaling")).toBeTruthy();
    expect(api.setMakoGame).not.toHaveBeenCalled();
  });
});

it("removes only frame generation and leaves the stored spatial scaling in the profile", async () => {
  const both = { enabled: true, scaling_enabled: true, scaling_factor: 1.5, scaling_sharpness: 0.8, mode: "fixed", multiplier: 2, target_fps: 120, max_multiplier: 3, flow: "balanced", performance: true };
  let stored: any = both;
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, profiles: {} });
  api.getMakoStatus.mockImplementation(async () => ({ supported: true, installed: true, dll: true, profiles: { "1": stored } }));
  api.setMakoGame.mockImplementation(async (_appid: string, config: any) => { stored = config === null ? null : { ...stored, ...config }; return { env: { MAKO_CONFIG: "x" }, wrappers: ["w"], profile: stored }; });
  api.managedLaunch.mockResolvedValue({ ok: true, preserved: { env: [], wrappers: [] } });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: "up.deactivate" }));
  await waitFor(() => expect(api.setMakoGame).toHaveBeenCalledWith("1", { enabled: false }));
  expect(api.setMakoGame).not.toHaveBeenCalledWith("1", null);
  await waitFor(() => expect((screen.getByRole("combobox", { name: "up.fg.title" }) as HTMLSelectElement).value).toBe("off"));
  expect(stored.scaling_enabled).toBe(true);
});

it("keeps discouraged OptiFG selectable and warns only after selection", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, lossless: false, dll: null });
  const apply = vi.fn(async () => {});
  render(<FrameGenRow appid="1" liveAppid={1} isNonSteam={false} gameRunning={false} recommendedRoutes={{}} routes={{ optiscaler: {} }} inputs={{}}
    optiscaler={{ fg: "on", route: "optiscaler" }} installedRoute="optiscaler" gpu="rdna3" onOptiscaler={vi.fn()} onApplyOptiscaler={apply} />);
  await waitFor(() => expect(screen.getByRole("button", { name: "up.deactivate" })).toBeTruthy());
  expect(screen.getByRole("option", { name: "up.fg.pick.optiscaler" })).toBeTruthy();
  expect(screen.getByText("up.fg.notRecommended")).toBeTruthy();
  expect(screen.queryByText("up.fg.own")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "up.deactivate" }));
  await waitFor(() => expect(apply).toHaveBeenCalledWith("off", null, null));
});
it("activates Lossless on ARM64 with its native layer, without touching Steam's branch", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, arm: true, installed: true, lossless: true, dll: "/lossless/Lossless.dll", profiles: {} });
  render(<FrameGenRow appid="1868140" liveAppid={1868140} isNonSteam={false} gameRunning={false} routes={{}} inputs={{ fsrfg: [] }} optiscaler={{ fg: "off", route: "game" }} installedRoute={null} gpu="amd" onOptiscaler={vi.fn()} />);
  const select = await screen.findByRole("combobox", { name: "up.fg.title" });
  fireEvent.change(select, { target: { value: "lsfg" } });
  steam.branch = "public";
  api.setLsfgGame.mockResolvedValue({ env: { LSFG_PROCESS: "pdc-1868140" } });
  try {
    fireEvent.click(await screen.findByRole("button", { name: "up.activate" }));
    await waitFor(() => expect(api.setLsfgGame).toHaveBeenCalledWith("1868140", expect.objectContaining({ model: "lsfg-3.1" })));
  } finally { steam.branch = "lsfg-vk"; }
  expect(vi.mocked(switchLosslessBranch)).not.toHaveBeenCalled();
});
it("says why Lossless is unavailable on ARM64 without a native layer", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, arm: true, unavailable: "lsfg_arm_no_layer", lossless: true, dll: "/lossless/Lossless.dll" });
  render(<FrameGenRow appid="1868140" liveAppid={1868140} isNonSteam={false} gameRunning={false} routes={{}} inputs={{ fsrfg: [] }} optiscaler={{ fg: "off", route: "game" }} installedRoute={null} gpu="amd" onOptiscaler={vi.fn()} />);
  const select = await screen.findByRole("combobox", { name: "up.fg.title" });
  fireEvent.change(select, { target: { value: "lsfg" } });
  expect(await screen.findByText("up.lsfg.armNoLayer")).toBeTruthy();
  expect(api.installLsfg).not.toHaveBeenCalled();
});

it("repairs incomplete Lossless from the saved profile without rewriting the game", async () => {
  const saved = { ...foreign, foreign: false, profiles: { "1": lsfgProfile({ flow_scale: 1 }) } };
  api.getLsfgStatus.mockResolvedValue(saved);
  api.installLsfg.mockImplementation(async () => {
    const repaired = { ...saved, installed: true };
    api.getLsfgStatus.mockResolvedValue(repaired);
    return repaired;
  });
  render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);

  const repair = await screen.findByRole("button", { name: "up.repair" });
  expect((screen.getByRole("combobox", { name: "up.lsfg.multiplier" }) as HTMLSelectElement).disabled).toBe(true);
  fireEvent.click(repair);

  await screen.findByRole("button", { name: "up.deactivate" });
  expect((screen.getByRole("combobox", { name: "up.lsfg.multiplier" }) as HTMLSelectElement).value).toBe("3");
  expect(api.installLsfg).toHaveBeenCalledOnce();
  expect(api.setLsfgGame).not.toHaveBeenCalled();
  expect(api.managedLaunch).not.toHaveBeenCalled();
});


it("offers HelixSR-FG alongside ANR and selects only on explicit activation", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, lossless: false, dll: null });
  const apply = vi.fn(async () => {});
  render(<FrameGenRow {...baseProps} gpu="rdna3" routes={{ game: { input: "dlssg" }, anr: {}, "helixsr-fg": {} }}
    inputs={{ dlssg: [] }} onOptiscaler={vi.fn()} onApplyOptiscaler={apply} />);

  const picker = await screen.findByRole("combobox", { name: "up.fg.title" });
  expect(screen.getByRole("option", { name: "up.fg.pick.anr" })).toBeTruthy();
  expect(readFrameGenContext().frame_gen_row?.anr_offered).toBe(true);
  expect(screen.getByRole("option", { name: "up.fg.pick.helixsr-fg" })).toBeTruthy();
  expect((picker as HTMLSelectElement).value).toBe("off");
  fireEvent.change(picker, { target: { value: "helixsr-fg" } });
  expect(apply).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "up.activate" }));
  await waitFor(() => expect(apply).toHaveBeenCalledWith("on", "helixsr-fg", null));
});

it("keeps the active Lossless profile when a running game would defer the OptiScaler switch", async () => {
  api.getLsfgStatus.mockResolvedValue({ ...foreign, installed: true, foreign: false, profiles: { "1": { multiplier: 2, flow_scale: 0.75, performance: true } } });
  api.setLsfgGame.mockResolvedValue({ env: {} });
  const apply = vi.fn(async () => {});
  render(<FrameGenRow {...baseProps} gameRunning routes={{ optiscaler: {} }} onOptiscaler={vi.fn()} onApplyOptiscaler={apply} />);
  const select = await screen.findByRole("combobox", { name: "up.fg.title" });
  fireEvent.change(select, { target: { value: "optiscaler" } });
  const save = await screen.findByRole("button", { name: "up.save" });
  if (!(save as HTMLButtonElement).disabled) {
    fireEvent.click(save);
    await screen.findByText("up.engine.gameRunning");
  }
  expect(api.setLsfgGame).not.toHaveBeenCalled();
  expect(apply).not.toHaveBeenCalled();
});

const running = (applied: Record<string, unknown>, pending: Record<string, boolean> = {}) => ({ observed: true, applied: { frame_generation_model: "mako-fg", ...applied }, pending });
let mounted: ReturnType<typeof render>;
async function mountRunningMako(fgMode = "balanced") {
  const start = { enabled: true, engine: 5 as const, mode: "fixed" as const, multiplier: 2, target_fps: 120, max_multiplier: 3, flow: "balanced" as const, fg_mode: fgMode, performance: false };
  let stored: Record<string, unknown> = start;
  api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false });
  api.getMakoStatus.mockImplementation(async () => ({ ...makoReady, version: "4.6.0", display_hdr: true, v5: { installed: true, ready: true, reason: null, version: "5.5.0" }, profiles: { "1": stored } }));
  api.setMakoGame.mockImplementation(async (_appid: string, patch: Record<string, unknown>) => {
    stored = { ...stored, ...patch };
    return { env: {}, wrappers: [], profile: stored };
  });
  mounted = render(<FrameGenRow {...baseProps} gameRunning onOptiscaler={vi.fn()} />);
  return screen.findByRole("combobox", { name: "up.mako.fgMode" });
}
const setMultiplier = async (value: string) => fireEvent.change(await screen.findByRole("combobox", { name: "up.lsfg.multiplier" }), { target: { value } });
const setFgMode = async (value: string) => fireEvent.change(await screen.findByRole("combobox", { name: "up.mako.fgMode" }), { target: { value } });
const settle = async () => { await act(async () => { await vi.advanceTimersByTimeAsync(2000); }); };
describe("Mako restart notice", () => {
  beforeEach(() => { vi.useFakeTimers({ shouldAdvanceTime: true }); });
  afterEach(() => { vi.useRealTimers(); });
  it("hides it for a live change and after reverting it", async () => {
    api.getMakoRuntime.mockResolvedValue(running({ multiplier: 2 }));
    await mountRunningMako();
    await setMultiplier("3"); await settle();
    await setMultiplier("2"); await settle();
    expect(api.getMakoRuntime).toHaveBeenCalledTimes(2);
    expect(screen.queryByText("up.mako.restart")).toBeNull();
  });
  it("shows it while Mako flags a pending restart and clears it once nothing is pending", async () => {
    api.getMakoRuntime.mockResolvedValue(running({}, { process_restart: true }));
    await mountRunningMako();
    await setMultiplier("3"); await settle();
    expect(screen.getByText("up.mako.restart")).toBeTruthy();
    api.getMakoRuntime.mockResolvedValue(running({}));
    await setMultiplier("2"); await settle();
    expect(screen.queryByText("up.mako.restart")).toBeNull();
  });
  it("shows it for an FG mode that differs from the launched one and drops it on revert", async () => {
    api.getMakoRuntime.mockResolvedValue({ ...running({}), launched: { engine: 5, fg_mode: "balanced" } });
    await mountRunningMako();
    await setFgMode("performance"); await settle();
    expect(screen.getByText("up.mako.restart")).toBeTruthy();
    await setFgMode("balanced"); await settle();
    expect(screen.queryByText("up.mako.restart")).toBeNull();
  });
  it("shows a restart notice for HDR until the saved setting matches the launch profile", async () => {
    api.getMakoRuntime.mockResolvedValue({ ...running({}), launched: { engine: 5, fg_mode: "balanced", hdr: false } });
    await mountRunningMako();
    fireEvent.click(screen.getByRole("button", { name: "up.mako.hdr" }));
    await settle();
    expect(screen.getByText("up.mako.restart")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "up.mako.hdr" }));
    await settle();
    expect(screen.queryByText("up.mako.restart")).toBeNull();
  });
  it("keeps the controls enabled while it waits for Mako to reload", async () => {
    api.getMakoRuntime.mockResolvedValue(running({ multiplier: 2 }));
    await mountRunningMako();
    await setMultiplier("3");
    await act(async () => { await vi.advanceTimersByTimeAsync(100); });
    expect((await screen.findByRole("button", { name: "up.deactivate" }) as HTMLButtonElement).disabled).toBe(false);
    expect(api.getMakoRuntime).not.toHaveBeenCalled();
  });
  it("retries until Mako requests what was saved before deciding", async () => {
    api.getMakoRuntime
      .mockResolvedValueOnce({ ...running({}, { process_restart: true }), requested: { multiplier: 2 } })
      .mockResolvedValue({ ...running({}), requested: { multiplier: 3 } });
    await mountRunningMako();
    await setMultiplier("3");
    await act(async () => { await vi.advanceTimersByTimeAsync(1600); });
    expect(screen.queryByText("up.mako.restart")).toBeNull();
    await act(async () => { await vi.advanceTimersByTimeAsync(1200); });
    expect(api.getMakoRuntime).toHaveBeenCalledTimes(2);
    expect(screen.queryByText("up.mako.restart")).toBeNull();
  });
  it("shows the notice when Mako never requests what was saved", async () => {
    api.getMakoRuntime.mockResolvedValue({ ...running({ multiplier: 2 }), requested: { multiplier: 2 } });
    await mountRunningMako();
    await setMultiplier("3");
    await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
    expect(api.getMakoRuntime.mock.calls.length).toBeGreaterThan(2);
    expect(screen.getByText("up.mako.restart")).toBeTruthy();
  });
  it("drops the answer of an older save once a newer one was made", async () => {
    let release: (value: unknown) => void = () => undefined;
    api.getMakoRuntime
      .mockReturnValueOnce(new Promise(resolve => { release = resolve; }))
      .mockResolvedValue({ ...running({}), requested: { multiplier: 2 } });
    await mountRunningMako();
    await setMultiplier("3");
    await act(async () => { await vi.advanceTimersByTimeAsync(1600); });
    await setMultiplier("2");
    release({ ...running({}, { process_restart: true }), requested: { multiplier: 3 } });
    await settle();
    expect(screen.queryByText("up.mako.restart")).toBeNull();
  });
  it("drops a pending Mako restart answer after deactivation", async () => {
    let release!: (value: unknown) => void;
    api.getMakoRuntime.mockReturnValueOnce(new Promise(resolve => { release = resolve; }));
    await mountRunningMako();
    await setMultiplier("3");
    await act(async () => { await vi.advanceTimersByTimeAsync(1600); });
    expect(api.getMakoRuntime).toHaveBeenCalledOnce();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "up.deactivate" })); });
    expect((screen.getByRole("combobox", { name: "up.fg.title" }) as HTMLSelectElement).value).toBe("off");
    await act(async () => { release(running({}, { process_restart: true })); });
    expect(screen.queryByText("up.mako.restart")).toBeNull();
  });
  it("keeps the restart notice when the saved mode differs from the applied mode without a launch snapshot", async () => {
    api.getMakoRuntime.mockResolvedValue(running({ mako_fg_mode: "balanced" }));
    await mountRunningMako("performance");
    await setMultiplier("3"); await settle();
    expect(screen.getByText("up.mako.restart")).toBeTruthy();
  });
  it("shows it when the engine differs from the launched one", async () => {
    api.getMakoRuntime.mockResolvedValue({ ...running({}), launched: { engine: 4, fg_mode: null } });
    await mountRunningMako();
    await setMultiplier("3"); await settle();
    expect(screen.getByText("up.mako.restart")).toBeTruthy();
  });
  it("falls back to the running model when the launch profile is unknown, and keeps the notice with no runtime", async () => {
    api.getMakoRuntime.mockResolvedValue(running({ frame_generation_model: "lossless-scaling" }));
    await mountRunningMako();
    await setMultiplier("3"); await settle();
    expect(screen.getByText("up.mako.restart")).toBeTruthy();
    api.getMakoRuntime.mockResolvedValue({ observed: false });
    await setMultiplier("2"); await settle();
    expect(screen.getByText("up.mako.restart")).toBeTruthy();
  });
});

it("announces both confirmed Lossless launch changes from the frame generation row", async () => {
  const ready = { ...foreign, installed: true, foreign: false };
  api.getLsfgStatus.mockResolvedValue(ready);
  api.setLsfgGame.mockImplementation(async (_appid, profile) => {
    api.getLsfgStatus.mockResolvedValue({ ...ready, profiles: profile ? { "1": profile } : {} });
    return { env: profile ? { LSFGVK_PROFILE: "pdc-1" } : {} };
  });
  const changed = vi.fn();
  window.addEventListener("pdc-lsfg-changed", changed);
  try {
    render(<FrameGenRow {...baseProps} onOptiscaler={vi.fn()} />);
    // Lossless Scaling 4 is on offer too, so 3.1 goes by its version.
    await screen.findByRole("option", { name: "Lossless Scaling 3.1" });
    fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg" } });
    const activate = await screen.findByRole("button", { name: "up.activate" });
    await act(async () => { fireEvent.click(activate); });
    const deactivate = await screen.findByRole("button", { name: "up.deactivate" });
    await act(async () => { fireEvent.click(deactivate); });
    expect(changed).toHaveBeenCalledTimes(2);
  } finally {
    window.removeEventListener("pdc-lsfg-changed", changed);
  }
});

describe("Mako restart notice against other messages", () => {
  beforeEach(() => { vi.useFakeTimers({ shouldAdvanceTime: true }); });
  afterEach(() => { vi.useRealTimers(); });
  const profile = { enabled: true, engine: 4, mode: "fixed", multiplier: 2, target_fps: 120, max_multiplier: 3, flow: "balanced", performance: true };

  it("keeps the error of a failed activation instead of letting a deferred check overwrite it", async () => {
    api.getLsfgStatus.mockResolvedValue({ ...foreign, foreign: false, profiles: { "1": { multiplier: 2, flow_scale: 0.75, performance: true } } });
    api.getMakoStatus.mockResolvedValue(makoReady);
    api.getMakoRuntime.mockResolvedValue({ observed: false });
    api.setMakoGame.mockResolvedValue({ env: {}, wrappers: [] });
    api.setLsfgGame.mockRejectedValue(new Error("disk"));
    render(<FrameGenRow {...baseProps} gameRunning onOptiscaler={vi.fn()} />);
    await screen.findByRole("option", { name: "Mako 4 Lossless" });
    fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "mako" } });
    fireEvent.click(await screen.findByRole("button", { name: "up.save" }));
    expect(await screen.findByText("up.error.generic")).toBeTruthy();
    await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
    expect(screen.getByText("up.error.generic")).toBeTruthy();
    expect(screen.queryByText("up.mako.restart")).toBeNull();
  });

  it("does not wipe the Lossless restart notice when switching away from Mako", async () => {
    api.getLsfgStatus.mockResolvedValue({ ...foreign, installed: true, foreign: false });
    api.getMakoStatus.mockResolvedValue({ ...makoReady, profiles: { "1": profile } });
    api.getMakoRuntime.mockResolvedValue({ observed: false });
    api.setMakoGame.mockResolvedValue({ env: {}, wrappers: [] });
    api.setLsfgGame.mockResolvedValue({ env: {} });
    render(<FrameGenRow {...baseProps} gameRunning onOptiscaler={vi.fn()} />);
    await screen.findByRole("option", { name: "Mako 4 Lossless" });
    fireEvent.change(screen.getByRole("combobox", { name: "up.fg.title" }), { target: { value: "lsfg" } });
    fireEvent.click(await screen.findByRole("button", { name: "up.save" }));
    expect(await screen.findByText("up.lsfg.restart")).toBeTruthy();
    await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
    expect(screen.getByText("up.lsfg.restart")).toBeTruthy();
    expect(api.getMakoRuntime).not.toHaveBeenCalled();
  });

  it("asks for no restart when the running game already carries its lsfg-vk profile, which reloads live", async () => {
    api.getLsfgStatus.mockResolvedValue({ ...foreign, installed: true, foreign: false, profiles: { "1": { name: "pdc-1", multiplier: 2, flow_scale: 0.75, performance: true } } });
    api.setLsfgGame.mockResolvedValue({ env: { LSFGVK_PROFILE: "pdc-1" }, running: true });
    render(<FrameGenRow {...baseProps} gameRunning onOptiscaler={vi.fn()} />);
    fireEvent.change(await screen.findByRole("combobox", { name: "up.lsfg.multiplier" }), { target: { value: "3" } });
    await waitFor(() => expect(api.setLsfgGame).toHaveBeenCalledWith("1", expect.objectContaining({ multiplier: 3 })));
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(screen.queryByText("up.lsfg.restart")).toBeNull();
  });

  it("shows no restart notice when the game closed while Mako was still unobserved", async () => {
    api.getMakoRuntime.mockResolvedValue({ observed: false });
    await mountRunningMako();
    await setMultiplier("3");
    mounted.rerender(<FrameGenRow {...baseProps} gameRunning={false} onOptiscaler={vi.fn()} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
    expect(api.getMakoRuntime).toHaveBeenCalled();
    expect(screen.queryByText("up.mako.restart")).toBeNull();
  });
});
