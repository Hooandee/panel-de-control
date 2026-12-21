// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { AmbientRuntime, AmbientSnapshot } from "../steam/runtime";
import { checkJinglePack, COMMUNITY_PACK } from "../steam/rpc";
import { BackgroundView } from "./BackgroundView";
import { SoundView } from "./SoundView";
import { openBackgroundLibrary } from "./BackgroundLibrary";
import { openMediaLibrary } from "./StationsModal";

vi.mock("@decky/ui", () => ({
  Focusable: ({ children }: any) => <div>{children}</div>,
  TextField: ({ label, value, onChange }: any) => <input aria-label={label} value={value} onChange={onChange} />,
}));
vi.mock("../steam/rpc", () => ({
  COMMUNITY_PACK: "Flapperultra02/Cocoon-Community-Jingles",
  checkJinglePack: vi.fn(),
  soundtrackStatus: vi.fn(async () => ({ files: {}, current: "", pending: 0, failed: [] })),
}));
vi.mock("../../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
vi.mock("../steam/runtime", () => ({ gameName: (id: string) => id, favoriteToStation: (favorite: unknown) => favorite }));
vi.mock("../steam/player", () => ({ trackSource: () => "music" }));
vi.mock("./BackgroundLibrary", () => ({ openBackgroundLibrary: vi.fn() }));
vi.mock("./StationsModal", () => ({ openMediaLibrary: vi.fn() }));
vi.mock("./NowPlaying", () => ({
  RoundButton: ({ label, onActivate }: any) => <button onClick={onActivate}>{label}</button>,
  NowPlaying: () => <div>Now playing</div>,
}));
vi.mock("./primitives", () => ({
  Button: ({ label, onActivate, disabled }: any) => <button disabled={disabled} onClick={onActivate}>{label}</button>,
  Caption: ({ children }: any) => <div>{children}</div>,
  Row: ({ title, onActivate }: any) => <button onClick={onActivate}>{title}</button>,
  Hint: ({ children }: any) => <span>{children}</span>,
  ChoiceRow: ({ label }: any) => <div>{label}</div>,
  ValueRow: ({ label, options, value, onChange }: any) => (
    <label>{label}<select value={value} onChange={(e) => onChange(e.target.value)}>
      {options.map((o: any) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select></label>
  ),
  SliderRow: ({ label }: any) => <div>{label}</div>,
  CornerPicker: ({ label }: any) => <div>{label}</div>,
  ToggleRow: ({ label, checked, onChange }: any) => <label>{label}<input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} /></label>,
  MoreSettings: ({ children }: any) => <div>{children}</div>,
  TileStrip: ({ children }: any) => <div>{children}</div>,
  Tile: ({ label, onActivate }: any) => <button onClick={onActivate}>{label}</button>,
  cardStyle: {},
}));

afterEach(() => { cleanup(); vi.clearAllMocks(); });

function fixture(enabled = true, pinned = "") {
  const runtime = {
    loadPreviews: vi.fn(), markPageOpen: vi.fn(), updateSettings: vi.fn(),
    isFavoriteTrack: vi.fn(), canFavoriteTrack: vi.fn(), canShowVideo: vi.fn(),
  } as unknown as AmbientRuntime;
  const snapshot = {
    state: { collections: [], settings: {
      background: { enabled, pinned, perGame: {}, intervalSec: 60, collections: [], gameArt: "mine", order: "shuffle", transition: "fade" },
      collections: { favorites: [] }, radio: { favorites: [] }, music: { enabled: true },
    } },
    current: { kind: "video", ref: "local:clip", name: "Clip", collection: "folder" },
    items: [{ ref: "local:clip" }], previewUrl: "http://localhost/clip", previews: {},
    scan: { music: [], collections: {} }, coveredBy: [], decision: { background: "panel" }, optimizing: false,
    player: { track: null, status: "idle" }, motion: "play",
  } as unknown as AmbientSnapshot;
  return { runtime, snapshot };
}

it("shows only the background switch while disabled, even with pending media status", () => {
  const props = fixture(false);
  props.snapshot.optimizing = true;
  props.snapshot.error = "no_space";
  const { container } = render(<BackgroundView {...props} />);
  expect(container.firstElementChild?.children.length).toBe(1);
  expect(screen.getByRole<HTMLInputElement>("checkbox").checked).toBe(false);
  expect(container.querySelector("video")).toBeNull();
  expect(screen.queryByText("ambient.lib.open")).toBeNull();
  expect(screen.queryByText("ambient.bg.change")).toBeNull();
  fireEvent.click(screen.getByRole("checkbox"));
  const update = vi.mocked(props.runtime.updateSettings).mock.calls[0][0];
  expect(update(props.snapshot.state!.settings).background.enabled).toBe(true);
});

it("explains that no trailers play while the theme's background is in charge", () => {
  const props = fixture();
  render(<BackgroundView {...props} />);
  expect(screen.queryByText("ambient.game.trailers.covered")).toBeNull();
  cleanup();
  const covered = fixture();
  Object.assign(covered.snapshot, { decision: { background: "theme" }, coveredBy: ["hooandee-loop"] });
  render(<BackgroundView {...covered} />);
  expect(screen.getByText("ambient.game.trailers.covered")).toBeTruthy();
});

it("places the background switch first and library directly below the enabled preview", () => {
  const props = fixture();
  const { container } = render(<BackgroundView {...props} />);
  const card = container.firstElementChild!;
  expect(card.children[0].textContent).toBe("ambient.bg.enabled");
  expect(card.children[1].querySelector("video")?.src).toBe("http://localhost/clip");
  expect(card.children[2]).toBe(screen.getByRole("button", { name: "ambient.lib.open" }));
  fireEvent.click(card.children[2]);
  expect(openBackgroundLibrary).toHaveBeenCalledOnce();
  expect(screen.getByText("ambient.bg.interval")).toBeTruthy();
  expect(screen.getByText("ambient.bg.order")).toBeTruthy();
  expect(screen.getByText("ambient.bg.transition")).toBeTruthy();
});

it("keeps the fixed/rotation choice but hides rotation options for a fixed background", () => {
  render(<BackgroundView {...fixture(true, "local:clip")} />);
  expect(screen.getByText("ambient.bg.change")).toBeTruthy();
  expect(screen.queryByText("ambient.bg.interval")).toBeNull();
  expect(screen.queryByText("ambient.bg.order")).toBeNull();
  expect(screen.queryByText("ambient.bg.transition")).toBeNull();
});

it("opens the music library directly below the player and before favorites", () => {
  render(<SoundView {...fixture()} />);
  const library = screen.getByRole("button", { name: "ambient.lib.open" });
  expect(screen.getByText("Now playing").nextElementSibling).toBe(library);
  expect(library.nextElementSibling).toBe(screen.getByText("ambient.radio.favorites"));
  fireEvent.click(library);
  expect(openMediaLibrary).toHaveBeenCalledWith("music");
});

function soundFixture() {
  const props = fixture();
  const state = props.snapshot.state!;
  Object.assign(state.settings.background, { gameThemes: true, gameAudio: "auto" });
  props.runtime.getSnapshot = () => props.snapshot;
  vi.mocked(props.runtime.updateSettings).mockImplementation(async (change) => { state.settings = change(state.settings); });
  return props;
}

it("opts into downloads on focus and lets the user include a shortcut without changing jingles", async () => {
  const props = soundFixture();
  const state = props.snapshot.state!;
  vi.stubGlobal("collectionStore", { allAppsCollection: { allApps: [
    { appid: 3815056865, app_type: 1073741824, display_name: "Pokémon Blue" },
  ] } });
  try {
    const { rerender } = render(<SoundView {...props} />);
    expect(screen.queryByLabelText("ambient.ost.mode")).toBeNull();
    fireEvent.click(screen.getByLabelText("ambient.ost.title"));
    rerender(<SoundView {...props} />);
    expect(screen.getByLabelText<HTMLSelectElement>("ambient.ost.mode").value).toBe("focus");
    fireEvent.change(screen.getByLabelText("ambient.ost.mode"), { target: { value: "selected" } });
    rerender(<SoundView {...props} />);
    fireEvent.click(await screen.findByText("Pokémon Blue"));
    fireEvent.click(screen.getByLabelText("ambient.ost.auto"));
    expect(state.settings.background).toMatchObject({ soundtracks: "selected", soundtrackIds: ["3815056865"] });
    expect(screen.getByLabelText<HTMLInputElement>("ambient.jingles.community").checked).toBe(true);
  } finally { vi.unstubAllGlobals(); }
});

it("only offers jingles when game music can play and defaults to continuing with the soundtrack", () => {
  const props = soundFixture();
  const state = props.snapshot.state!;
  const { rerender } = render(<SoundView {...props} />);
  const toggle = screen.getByLabelText<HTMLInputElement>("ambient.jingles.community");
  expect(toggle.checked).toBe(true);
  expect(screen.getByText("ambient.jingles.preparing")).toBeTruthy();
  props.snapshot.jingleStatus = [{ slug: COMMUNITY_PACK, name: "", count: 0, updated: 0, error: null }];
  rerender(<SoundView {...props} />);
  expect(screen.getByText("ambient.jingles.preparing")).toBeTruthy();
  expect(screen.queryByText(/ambient\.jingles\.count/)).toBeNull();
  props.snapshot.jingleStatus = [{ slug: COMMUNITY_PACK, name: "Community", count: 22, updated: 1, error: null }];
  rerender(<SoundView {...props} />);
  expect(screen.queryByText("ambient.jingles.preparing")).toBeNull();
  expect(screen.getByText(/ambient\.jingles\.count/)).toBeTruthy();
  const end = screen.getByLabelText<HTMLSelectElement>("ambient.jingles.end");
  expect(end.value).toBe("soundtrack");
  fireEvent.change(end, { target: { value: "loop" } });
  fireEvent.click(toggle);
  expect(state.settings.background).toMatchObject({ jingleEnd: "loop", jinglePacks: [{ slug: COMMUNITY_PACK, enabled: false }] });
  rerender(<SoundView {...props} />);
  expect(screen.queryByLabelText("ambient.jingles.end")).toBeNull();
  expect(screen.queryByText("ambient.jingles.resume")).toBeNull();
  state.settings.background.gameAudio = "trailerOnly";
  rerender(<SoundView {...props} />);
  expect(screen.queryByLabelText("ambient.jingles.community")).toBeNull();
  expect(screen.queryByLabelText("ambient.jingles.input")).toBeNull();
  Object.assign(state.settings.background, { gameThemes: false, gameAudio: "auto" });
  rerender(<SoundView {...props} />);
  expect(screen.queryByLabelText("ambient.jingles.end")).toBeNull();
  expect(screen.queryByLabelText("ambient.jingles.input")).toBeNull();
});

it("checks a pasted pack on confirmation only, saves the resolved slug and lets you disable or remove it", async () => {
  const props = soundFixture();
  const state = props.snapshot.state!;
  state.settings.background.jinglePacks = [];
  const pack = { slug: "user/music", name: "Mix", count: 10, updated: 1, error: null };
  vi.mocked(checkJinglePack).mockResolvedValueOnce({ ...pack, error: "missing" }).mockResolvedValueOnce(pack);
  const { rerender } = render(<SoundView {...props} />);
  expect(screen.getByLabelText<HTMLInputElement>("ambient.jingles.community").checked).toBe(false);
  const input = screen.getByLabelText("ambient.jingles.input");
  fireEvent.change(input, { target: { value: "user/missing" } });
  expect(checkJinglePack).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText("ambient.jingles.add"));
  await screen.findByText("ambient.jingles.missing");
  expect(props.runtime.updateSettings).not.toHaveBeenCalled();
  fireEvent.change(input, { target: { value: " https://github.com/user/music " } });
  fireEvent.click(screen.getByText("ambient.jingles.add"));
  await screen.findByDisplayValue("");
  expect(checkJinglePack).toHaveBeenLastCalledWith("https://github.com/user/music");
  expect(state.settings.background.jinglePacks).toEqual([{ slug: pack.slug, enabled: true }]);
  props.snapshot.jingleStatus = [pack];
  rerender(<SoundView {...props} />);
  fireEvent.click(screen.getByLabelText("Mix"));
  expect(state.settings.background.jinglePacks[0].enabled).toBe(false);
  fireEvent.click(screen.getByText("ambient.coll.remove"));
  expect(state.settings.background.jinglePacks).toEqual([]);
});
