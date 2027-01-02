// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  candidates: [] as { path: string; filename: string; size: number; modified?: string; identity?: string }[],
  added: null as unknown,
  opened: null as unknown,
}));
vi.mock("@decky/api", () => ({ openFilePicker: vi.fn() }));
vi.mock("@decky/ui", () => ({
  Navigation: { NavigateToExternalWeb: (url: string) => { api.opened = url; } },
  TextField: ({ value, onChange }: any) => <input aria-label="password" value={value} onChange={onChange} />,
}));
vi.mock("../api", () => ({
  getUpscalerModCandidates: vi.fn(async () => ({ folder: "/home/deck/Downloads", candidates: api.candidates })),
  addUpscalerMod: vi.fn(async (_appid: string, path: string) => { api.added = path; return { appid: "1245620", mod: { applied: false } }; }),
  removeUpscalerMod: vi.fn(),
  setEclipseMod: vi.fn(async () => ({ appid: "1903340", install: {}, eclipse: { state: "active" } })),
  addUpscalerUserFile: vi.fn(),
  getUpscalerUserFileCandidates: vi.fn(),
}));
const hold = vi.hoisted(() => vi.fn());
vi.mock("./pageMemory", () => ({ holdPage: hold }));
vi.mock("../i18n", () => ({ useI18n: () => ({ t: (key: string, params?: Record<string, unknown>) => (params?.name ? `${key} ${params.name}` : key) }) }));
vi.mock("./parts", () => ({
  ListCard: ({ children }: any) => <div>{children}</div>,
  ListRow: ({ label, detail, caption, onPress, busy, disabled }: any) => <button onClick={() => { if (!busy && !disabled) onPress?.(); }}>{[label, detail, caption].filter(Boolean).join(" | ")}</button>,
  Note: ({ children }: any) => <p>{children}</p>,
}));

import { ModFile, modDownload, wikiModName } from "./ModFile";
import { EclipseMod } from "./EclipseMod";
import { cancelUserFileWatch, MOD_WATCH, takePendingReinstall, watchingFor } from "./userFileWatch";

afterEach(() => { cancelUserFileWatch(); cleanup(); vi.useRealTimers(); });

const PATREON = "https://www.patreon.com/huutaiii/posts/erss-v6-free-for-125972766";

it("offers Eclipse on a newer build and adopts its download without reinstalling FSR", async () => {
  vi.useFakeTimers();
  const { setEclipseMod } = await import("../api");
  const onDetail = vi.fn();
  const mod = { state: "off" as const, older: true, url: "https://www.nexusmods.com/clairobscurexpedition33/mods/498?tab=files&file_id=3856" };
  api.candidates = [];
  render(<EclipseMod appid="1903340" mod={mod} disabled={false} onDetail={onDetail} />);
  expect(screen.getAllByRole("button")).toHaveLength(1);
  fireEvent.click(screen.getByText("up.eclipse.enable | up.eclipse.older"));
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.download")); });
  expect(api.opened).toBe(mod.url);
  api.candidates = ["ECLIPSE-372-1-1.rar", "ECLIPSE 498 1.5.6.rar"].map((filename) => ({ filename, size: 12, path: "/downloads/" + filename }));
  await act(async () => { await vi.advanceTimersByTimeAsync(6000); });
  expect(setEclipseMod).toHaveBeenCalledWith("1903340", "/downloads/ECLIPSE 498 1.5.6.rar");
  expect(onDetail).toHaveBeenCalled();
  expect(takePendingReinstall("1903340")).toBe(false);
});

it.each(["unchanged", "before retry", "during RPC"])("retries the same Dawnwalker download after closing the game (replacement: %s)", async replacement => {
  vi.useFakeTimers();
  const { setEclipseMod } = await import("../api");
  vi.mocked(setEclipseMod).mockClear().mockRejectedValueOnce(new Error("game_running"));
  const filename = "The_Blood_of_Dawnwalker_v1.2.0_Graphics_Opt_Mod_22.11.2026.rar";
  const mod = { state: "off" as const, older: true, url: `https://file.steamdeckbase.org/Eclipse_Mods/${filename}` };
  const card = <EclipseMod appid="3751260" mod={mod} disabled={false} onDetail={vi.fn()} />;
  api.candidates = [];
  render(card);
  fireEvent.click(screen.getByText("up.eclipse.enable | up.eclipse.older"));
  await act(async () => fireEvent.click(screen.getByText("up.userFile.download")));
  cleanup();
  const file = { filename, path: `/downloads/${filename}`, size: 145456291, modified: "1", identity: "original" };
  api.candidates = [file];
  await act(async () => vi.advanceTimersByTimeAsync(10000));
  render(card);
  expect(screen.getByText("up.engine.gameRunning")).toBeTruthy();
  if (replacement === "before retry") api.candidates = [{ ...file, modified: "2" }];
  if (replacement === "during RPC") vi.mocked(setEclipseMod).mockRejectedValueOnce(new Error("mod_download_changed"));
  await act(async () => fireEvent.click(screen.getByText("up.retry")));
  expect(setEclipseMod).toHaveBeenCalledTimes(replacement === "before retry" ? 1 : 2);
  if (replacement !== "before retry") expect(setEclipseMod).toHaveBeenLastCalledWith("3751260", file.path, file.identity);
  if (replacement !== "unchanged") expect(screen.getByText("up.userFile.choose")).toBeTruthy();
  expect(screen.queryByText("up.retry")).toBeNull();
});

it("replaces a stale running-game warning when Eclipse rejects the archive on retry", async () => {
  vi.useFakeTimers();
  const { setEclipseMod } = await import("../api");
  vi.mocked(setEclipseMod).mockRejectedValueOnce(new Error("game_running")).mockRejectedValueOnce(new Error("mod_layout"));
  const mod = { state: "off" as const, older: false, url: "https://file.steamdeckbase.org/Eclipse_Mods/Dawnwalker.rar" };
  const card = <EclipseMod appid="3751260" mod={mod} disabled={false} onDetail={vi.fn()} />;
  api.candidates = [];
  render(card);
  fireEvent.click(screen.getByText("up.eclipse.enable"));
  await act(async () => fireEvent.click(screen.getByText("up.userFile.download")));
  api.candidates = [{ filename: "Dawnwalker.rar", path: "/downloads/Dawnwalker.rar", size: 145456291, modified: "1", identity: "original" }];
  await act(async () => vi.advanceTimersByTimeAsync(10000));
  await act(async () => fireEvent.click(screen.getByText("up.retry")));
  cleanup();
  render(card);
  expect(screen.getByText("up.eclipse.failed")).toBeTruthy();
  expect(screen.queryByText("up.retry")).toBeNull();
});

it("selects the exact community archive even when another Eclipse download finishes first", async () => {
  vi.useFakeTimers();
  const { setEclipseMod } = await import("../api");
  api.candidates = [];
  const mod = { state: "off" as const, older: false, url: "https://file.steamdeckbase.org/Eclipse_Mods/The_Witcher_3.7z" };
  render(<EclipseMod appid="292030" mod={mod} disabled={false} onDetail={vi.fn()} />);
  fireEvent.click(screen.getByText("up.eclipse.enable"));
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.download")); });
  api.candidates = ["ECLIPSE.zip", "The_Witcher_3 (1).7z"].map(filename => ({ filename, size: 12, path: "/downloads/" + filename }));
  await act(async () => { await vi.advanceTimersByTimeAsync(6000); });
  expect(setEclipseMod).toHaveBeenLastCalledWith("292030", "/downloads/The_Witcher_3 (1).7z");
});

it("detects Steam replacing an existing download with the same name and size", async () => {
  vi.useFakeTimers();
  const { setEclipseMod } = await import("../api");
  const mod = { state: "off" as const, older: false, url: "https://file.steamdeckbase.org/Eclipse_Mods/Cyberpunk.7z" };
  const file = { path: "/downloads/Cyberpunk.7z", filename: "Cyberpunk.7z", size: 12 };
  api.candidates = [{ ...file, modified: "1" }];
  const onDetail = vi.fn();
  render(<EclipseMod appid="1091500" mod={mod} disabled={false} onDetail={onDetail} />);
  fireEvent.click(screen.getByText("up.eclipse.enable"));
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.download")); });
  await act(async () => { await vi.advanceTimersByTimeAsync(6000); });
  expect(onDetail).not.toHaveBeenCalled();
  api.candidates = [{ ...file, modified: "2" }];
  await act(async () => { await vi.advanceTimersByTimeAsync(6000); });
  expect(setEclipseMod).toHaveBeenLastCalledWith("1091500", file.path);
});

it("clears a failed Eclipse download after choosing a working archive and reopening the card", async () => {
  vi.useFakeTimers();
  const { openFilePicker } = await import("@decky/api");
  const { setEclipseMod } = await import("../api");
  const mod = { state: "off" as const, older: false, url: "https://file.steamdeckbase.org/Eclipse_Mods/Dawnwalker.rar" };
  const props = { appid: "3751260", disabled: false, onDetail: vi.fn() };
  api.candidates = [];
  const first = render(<EclipseMod {...props} mod={mod} />);
  fireEvent.click(screen.getByText("up.eclipse.enable"));
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.download")); });
  vi.mocked(setEclipseMod).mockRejectedValueOnce(new Error("mod_layout"));
  api.candidates = [{ path: "/downloads/Dawnwalker.rar", filename: "Dawnwalker.rar", size: 12 }];
  await act(async () => { await vi.advanceTimersByTimeAsync(6000); });
  expect(screen.getByText("up.eclipse.failed")).toBeTruthy();
  vi.mocked(openFilePicker).mockResolvedValueOnce({ realpath: "/downloads/fixed.rar" } as never);
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.choose")); });
  expect(props.onDetail).toHaveBeenCalled();
  first.unmount();
  render(<EclipseMod {...props} mod={{ ...mod, state: "active" }} />);
  expect(screen.queryByText("up.eclipse.failed")).toBeNull();
});

it("names the mod from the wiki page title and downloads it from its page, else the wiki", () => {
  expect(wikiModName("Elden-Ring-(ERSS‐FG)")).toBe("ERSS-FG");
  expect(wikiModName("Persona-3-Reload")).toBeNull();
  expect(modDownload({ mod_download: PATREON, recipe_info: null })).toBe(PATREON);
  expect(modDownload({ mod_download: null, recipe_info: { page: "Elden-Ring-(ERSS‐FG)" } as never }))
    .toBe("https://github.com/optiscaler/OptiScaler/wiki/Elden-Ring-(ERSS%E2%80%90FG)");
});

it("offers Download and Choose file for a mod the game needs, and nothing else", async () => {
  await act(async () => { render(<ModFile appid="1245620" mod={null} needed name="ERSS-FG" download={PATREON} onDetail={vi.fn()} />); });
  expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual([
    "up.mod.named ERSS-FG | up.userFile.missing | up.mod.required", "up.userFile.download", "up.userFile.choose",
  ]);
});

it("adds the archive once the download finishes landing in Downloads", async () => {
  vi.useFakeTimers();
  const onDetail = vi.fn();
  api.candidates = [];
  await act(async () => { render(<ModFile appid="1245620" mod={null} needed name="ERSS-FG" download={PATREON} onDetail={onDetail} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.download")); });
  expect(api.opened).toBe(PATREON);
  api.candidates = [{ path: "/home/deck/Downloads/ERSS-FG free v4.zip", filename: "ERSS-FG free v4.zip", size: 1000 }];
  await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
  expect(api.added).toBeNull();
  await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
  expect(api.added).toBe("/home/deck/Downloads/ERSS-FG free v4.zip");
  expect(onDetail).toHaveBeenCalled();
});

it("says a mod waits for the upscaler to reinstall and offers to do it", async () => {
  const mod = { filename: "ERSS-FG free v4.zip", count: 12, files: [], native_dlls: ["d3d12"], applied: false };
  const onApply = vi.fn();
  await act(async () => { render(<ModFile appid="1245620" mod={mod} needed name="ERSS-FG" download={PATREON} onDetail={vi.fn()} onApply={onApply} />); });
  expect(screen.getByText("up.mod.named ERSS-FG | up.mod.state.pending | ERSS-FG free v4.zip")).toBeTruthy();
  expect(screen.queryByText("up.userFile.download")).toBeNull();
  fireEvent.click(screen.getByText("up.mod.apply"));
  expect(onApply).toHaveBeenCalled();
});

it("keeps to one row on games that need no mod", async () => {
  await act(async () => { render(<ModFile appid="1627720" mod={null} needed={false} name={null} download={null} onDetail={vi.fn()} />); });
  expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["up.mod.add"]);
});

it("lets the user pick a loose DLL for a game that needs no mod", async () => {
  const { openFilePicker } = await import("@decky/api");
  const { addUpscalerMod } = await import("../api");
  const path = "/home/deck/Downloads/graphics.dll";
  vi.mocked(openFilePicker).mockResolvedValueOnce({ realpath: path } as never);

  await act(async () => { render(<ModFile appid="1627720" mod={null} needed={false} name={null} download={null} onDetail={vi.fn()} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.mod.add")); });

  expect(openFilePicker).toHaveBeenLastCalledWith(0, "/home/deck/Downloads", true, true, undefined, ["zip", "7z", "rar", "dll"]);
  expect(addUpscalerMod).toHaveBeenLastCalledWith("1627720", path, undefined);
});

it("lets the download wait be cancelled", async () => {
  await act(async () => { render(<ModFile appid="1245620" mod={null} needed name="ERSS-FG" download={PATREON} onDetail={vi.fn()} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.download")); });
  await act(async () => { fireEvent.click(screen.getByText(/up.userFile.waiting/)); });
  expect(screen.getByText("up.userFile.download")).toBeTruthy();
});

it("keeps the error from a picked archive after the picker closed and reopened the panel", async () => {
  const { openFilePicker } = await import("@decky/api");
  const { addUpscalerMod } = await import("../api");
  vi.mocked(openFilePicker).mockResolvedValueOnce({ realpath: "/home/deck/Downloads/broken.7z" } as never);
  vi.mocked(addUpscalerMod).mockRejectedValueOnce(Object.assign(new Error("mod_unreadable"), { pythonTraceback: "RuntimeError: mod_unreadable" }));
  const first = render(<ModFile appid="999" mod={null} needed name="X" download={null} onDetail={vi.fn()} />);
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.choose")); });
  first.unmount();
  await act(async () => { render(<ModFile appid="999" mod={null} needed name="X" download={null} onDetail={vi.fn()} />); });
  expect(screen.getByText("up.error.mod_unreadable")).toBeTruthy();
});

it("shows how much of the mod has downloaded while waiting", async () => {
  vi.useFakeTimers();
  const { getUpscalerModCandidates } = await import("../api");
  await act(async () => { render(<ModFile appid="1245620" mod={null} needed name="ERSS-FG" download={PATREON} onDetail={vi.fn()} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.download")); });
  vi.mocked(getUpscalerModCandidates).mockResolvedValue({ folder: "/home/deck/Downloads", candidates: [], downloading: { filename: "x.7z.crdownload", size: 47185920 } });
  await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
  expect(screen.getByText(/up.mod.downloading/)).toBeTruthy();
});

it("asks for the password of a protected archive and uses it", async () => {
  const { openFilePicker } = await import("@decky/api");
  const { addUpscalerMod } = await import("../api");
  vi.mocked(openFilePicker).mockResolvedValueOnce({ realpath: "/home/deck/Downloads/ERSS-FG-v4.14.1-Release.7z" } as never);
  vi.mocked(addUpscalerMod).mockRejectedValueOnce(Object.assign(new Error("mod_password"), { pythonTraceback: "RuntimeError: mod_password" }));
  await act(async () => { render(<ModFile appid="1245620" mod={null} needed name="ERSS-FG" download={PATREON} onDetail={vi.fn()} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.choose")); });
  expect(screen.getByText("up.error.mod_password")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("password"), { target: { value: "free" } });
  await act(async () => { fireEvent.click(screen.getByText("up.mod.usePassword")); });
  expect(addUpscalerMod).toHaveBeenLastCalledWith("1245620", "/home/deck/Downloads/ERSS-FG-v4.14.1-Release.7z", "free");
});

it("shows only the password step while an archive waits for it, and Cancel brings the card back", async () => {
  const { openFilePicker } = await import("@decky/api");
  const { addUpscalerMod } = await import("../api");
  vi.mocked(openFilePicker).mockResolvedValueOnce({ realpath: "/home/deck/Downloads/ERSS-FG-v4.14.1-Release.7z" } as never);
  vi.mocked(addUpscalerMod).mockRejectedValueOnce(Object.assign(new Error("mod_password"), { pythonTraceback: "RuntimeError: mod_password" }));
  await act(async () => { render(<ModFile appid="777" mod={null} needed name="ERSS-FG" download={PATREON} onDetail={vi.fn()} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.choose")); });
  expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual([
    "up.mod.named ERSS-FG | up.userFile.missing | ERSS-FG-v4.14.1-Release.7z", "up.mod.usePassword", "up.cancel",
  ]);
  expect(screen.getByText("up.error.mod_password")).toBeTruthy();
  await act(async () => { fireEvent.click(screen.getByText("up.cancel")); });
  expect(screen.queryByLabelText("password")).toBeNull();
  expect(screen.queryByText("up.error.mod_password")).toBeNull();
  expect(screen.getByText("up.userFile.choose")).toBeTruthy();
  expect(screen.getByText("up.userFile.download")).toBeTruthy();
});

it("keeps the game page open across the file picker and Steam's browser", async () => {
  const { openFilePicker } = await import("@decky/api");
  vi.mocked(openFilePicker).mockResolvedValueOnce(null as never);
  hold.mockClear();
  await act(async () => { render(<ModFile appid="1245620" mod={null} needed name="ERSS-FG" download={PATREON} onDetail={vi.fn()} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.choose")); });
  expect(hold).toHaveBeenCalledTimes(1);
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.download")); });
  expect(hold).toHaveBeenCalledTimes(2);
});

it("keeps a download's password error for when the card comes back", async () => {
  vi.useFakeTimers();
  const { addUpscalerMod, getUpscalerModCandidates } = await import("../api");
  vi.mocked(getUpscalerModCandidates).mockImplementation(async () => ({ folder: "/home/deck/Downloads", candidates: api.candidates }));
  api.candidates = [];
  const first = render(<ModFile appid="1245620" mod={null} needed name="ERSS-FG" download={PATREON} onDetail={vi.fn()} />);
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.download")); });
  first.unmount();
  vi.mocked(addUpscalerMod).mockRejectedValueOnce(Object.assign(new Error("mod_password"), { pythonTraceback: "RuntimeError: mod_password" }));
  api.candidates = [{ path: "/home/deck/Downloads/ERSS-FG.7z", filename: "ERSS-FG.7z", size: 1000 }];
  await act(async () => { await vi.advanceTimersByTimeAsync(7000); });
  await act(async () => { render(<ModFile appid="1245620" mod={null} needed name="ERSS-FG" download={PATREON} onDetail={vi.fn()} />); });
  expect(screen.getByText("up.error.mod_password")).toBeTruthy();
  expect(screen.getByLabelText("password")).toBeTruthy();
  await act(async () => { fireEvent.click(screen.getByText("up.cancel")); });
});

it("stops waiting for the download once the user picks a file", async () => {
  const { openFilePicker } = await import("@decky/api");
  vi.mocked(openFilePicker).mockResolvedValueOnce({ realpath: "/home/deck/Downloads/mine.zip" } as never);
  await act(async () => { render(<ModFile appid="1245620" mod={null} needed name="ERSS-FG" download={PATREON} onDetail={vi.fn()} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.download")); });
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.choose")); });
  expect(watchingFor("1245620", MOD_WATCH)).toBe(false);
});

it("says the download never arrived once the wait runs out", async () => {
  // PDC-JXY8 (#1443)
  vi.useFakeTimers();
  api.candidates = [];
  await act(async () => { render(<ModFile appid="1196590" mod={null} needed name={null} download={PATREON} onDetail={vi.fn()} />); });
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.download")); });
  await act(async () => { await vi.advanceTimersByTimeAsync(16 * 60 * 1000); });
  expect(screen.getByText("up.error.watch_expired")).toBeTruthy();
  expect(screen.getByText("up.userFile.download")).toBeTruthy();
});

it("keeps the reason an Eclipse archive was refused when the picker closed the panel", async () => {
  const { openFilePicker } = await import("@decky/api");
  const { setEclipseMod } = await import("../api");
  const mod = { state: "off" as const, older: false, url: "https://www.nexusmods.com/silenthill2/mods/372?tab=files&file_id=1270" };
  const props = { appid: "2124490", mod, disabled: false, onDetail: vi.fn() };
  let choose: (file: unknown) => void = () => undefined;
  vi.mocked(openFilePicker).mockReturnValueOnce(new Promise((resolve) => { choose = resolve; }) as never);
  vi.mocked(setEclipseMod).mockRejectedValueOnce(new Error("mod_rar_unsupported"));
  const first = render(<EclipseMod {...props} />);
  fireEvent.click(screen.getByText("up.eclipse.enable"));
  await act(async () => { fireEvent.click(screen.getByText("up.userFile.choose")); });
  first.unmount();
  await act(async () => { choose({ realpath: "/home/deck/Downloads/mod.rar" }); });
  render(<EclipseMod {...props} />);
  expect(screen.getByText("up.error.mod_rar_unsupported")).toBeTruthy();
});
