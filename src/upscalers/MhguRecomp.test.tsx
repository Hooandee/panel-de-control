// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  candidates: [] as { path: string; filename: string; size: number }[],
  opened: null as string | null,
  installed: null as string | null,
}));
vi.mock("@decky/ui", () => ({ Navigation: { NavigateToExternalWeb: (url: string) => { api.opened = url; } } }));
vi.mock("../api", () => ({
  setMhguRecomp: vi.fn(),
  removeMhguHd: vi.fn(),
  getMhguHdCandidates: vi.fn(async () => ({ candidates: api.candidates })),
  installMhguHd: vi.fn(async (appid: string, path: string) => {
    api.installed = path;
    return { id: "j1", kind: "mhgu_hd", appid, state: "running", phase: "extract", done: 0, total: 0, error: null };
  }),
  getUpscalersGame: vi.fn(async (appid: string) => ({ appid })),
  addUpscalerMod: vi.fn(), addUpscalerUserFile: vi.fn(), getUpscalerModCandidates: vi.fn(), getUpscalerUserFileCandidates: vi.fn(),
}));
const track = vi.hoisted(() => vi.fn());
vi.mock("./jobRunner", () => ({ trackJob: track }));
vi.mock("./eclipseLaunch", () => ({ changeEclipse: vi.fn() }));
vi.mock("./pageMemory", () => ({ holdPage: vi.fn() }));
vi.mock("../i18n", () => ({ useI18n: () => ({ lang: "es", t: (key: string) => key }) }));
vi.mock("./parts", () => ({
  Label: ({ children }: any) => <h3>{children}</h3>,
  ListCard: ({ children }: any) => <div>{children}</div>,
  ListRow: ({ label, onPress, busy, disabled }: any) => <button onClick={() => { if (!busy && !disabled) onPress?.(); }}>{label}</button>,
  Note: ({ children }: any) => <p>{children}</p>,
  SegmentRow: () => null,
}));

import { MhguRecomp } from "./MhguRecomp";
import { cancelUserFileWatch, MHGU_HD_WATCH, watchingFor } from "./userFileWatch";

afterEach(() => { cancelUserFileWatch(); cleanup(); vi.useRealTimers(); api.opened = null; api.installed = null; });

const game = { appid: "2628590755", liveAppid: 2628590755, isNonSteam: true };
const PAGE = "https://www.mediafire.com/file/kq4f9pvzyjzues7/MHGU_HD_Pixel_Pack_4.0_Installer.zip/file";
const mod = {
  state: "active" as const, quality: "quality" as const, bundled: true,
  hd: { state: "off" as const, page: PAGE, download_size: 1835225164, size: 1368820443 },
};

it("opens the author's page and unpacks the pack as soon as it lands in Downloads", async () => {
  vi.useFakeTimers();
  api.candidates = [];
  render(<MhguRecomp game={game} mod={mod} disabled={false} onDetail={vi.fn()} />);

  await act(async () => { fireEvent.click(screen.getByText("up.mhgu.hd.install")); });

  expect(api.opened).toBe(PAGE);
  expect(watchingFor(game.appid, MHGU_HD_WATCH)).toBe(true);
  api.candidates = [{ path: "/home/deck/Downloads/pack.zip", filename: "pack.zip", size: 1835225164 }];
  await act(async () => { await vi.advanceTimersByTimeAsync(7000); });
  expect(api.installed).toBe("/home/deck/Downloads/pack.zip");
  expect(track).toHaveBeenCalledWith(expect.objectContaining({ kind: "mhgu_hd" }), game);
});

it("installs a pack already in Downloads without opening the page", async () => {
  api.candidates = [{ path: "/home/deck/Desktop/pack.exe", filename: "pack.exe", size: 1836151484 }];
  render(<MhguRecomp game={game} mod={mod} disabled={false} onDetail={vi.fn()} />);

  await act(async () => { fireEvent.click(screen.getByText("up.mhgu.hd.install")); });

  expect(api.opened).toBeNull();
  expect(api.installed).toBe("/home/deck/Desktop/pack.exe");
});

it("keeps waiting for a slow download well past fifteen minutes", async () => {
  vi.useFakeTimers();
  api.candidates = [];
  render(<MhguRecomp game={game} mod={mod} disabled={false} onDetail={vi.fn()} />);
  await act(async () => { fireEvent.click(screen.getByText("up.mhgu.hd.install")); });

  await act(async () => { vi.setSystemTime(Date.now() + 3 * 60 * 60 * 1000); await vi.advanceTimersByTimeAsync(3000); });
  api.candidates = [{ path: "/home/deck/Downloads/pack.zip", filename: "pack.zip", size: 1835225164 }];
  await act(async () => { await vi.advanceTimersByTimeAsync(7000); });

  expect(api.installed).toBe("/home/deck/Downloads/pack.zip");
});
