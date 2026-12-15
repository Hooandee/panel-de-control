// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { EInkDesign, EInkPrefs, EInkState } from "../../api";

const api = vi.hoisted(() => ({
  state: vi.fn(), setPrefs: vi.fn(), list: vi.fn(), remove: vi.fn(), search: vi.fn(), pause: vi.fn(),
}));
const modal = vi.hoisted(() => ({ last: null as unknown }));
const engine = vi.hoisted(() => ({
  render: vi.fn(), show: vi.fn(async () => "queued"), repaint: vi.fn(),
  // The real one resolves Surprise by the day; here a look that does not move with the clock.
  styleFor: vi.fn((screen: string, settings: EInkPrefs) => {
    const chosen = settings.styles?.[screen as keyof typeof settings.styles] ?? settings.style ?? "surprise";
    return chosen === "surprise" ? "editorial" : chosen;
  }),
}));

vi.mock("@decky/ui", () => ({
  DialogButton: ({ children, onClick, style, "aria-label": label }: any) => <button style={style} aria-label={label} onClick={onClick}>{children}</button>,
  // The gamepad's options button is what throws a design away: a button of its own here.
  Focusable: ({ children, onClick, style, "aria-label": label, onOptionsButton }: any) => (
    <div style={style} aria-label={label} onClick={onClick}>
      {children}
      {onOptionsButton && <button aria-label={`options:${label}`} onClick={onOptionsButton} />}
    </div>
  ),
  PanelSectionRow: ({ children }: any) => <div>{children}</div>,
  ToggleField: ({ label, checked, onChange }: any) => <button aria-label={label} aria-pressed={checked} onClick={() => onChange(!checked)} />,
  NavEntryPositionPreferences: { MAINTAIN_X: 2 },
  Spinner: () => <div />,
}));
vi.mock("../../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
vi.mock("../../api", () => ({
  getEInkState: api.state, setEInkPrefs: api.setPrefs, listEInkDesigns: api.list, deleteEInkDesign: api.remove,
  searchEInk: api.search, pauseJsauxEInkApp: api.pause,
}));
vi.mock("./engine", () => ({
  renderScreen: engine.render, showOnPanel: engine.show,
  repaintEInk: engine.repaint, styleFor: engine.styleFor,
}));
vi.mock("./frame", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  digest: vi.fn(async () => "digest"),
}));
vi.mock("./InkPreview", () => ({ InkPreview: () => <div data-testid="preview" /> }));
vi.mock("../parts", () => ({
  chunk: <T,>(list: T[], size: number) => Array.from({ length: Math.ceil(list.length / size) }, (_, i) => list.slice(i * size, i * size + size)),
  AccessoryLoading: ({ failed }: any) => <div>{failed ? "accessories.loadFailed" : "loading"}</div>,
  SettingDropdown: ({ label }: any) => <div>{label}</div>,
  SectionLabel: ({ children }: any) => <div>{children}</div>,
  StatusPill: ({ label }: any) => <div>{label}</div>,
  OptionSwatch: ({ label, onPick }: any) => <button onClick={onPick}>{label}</button>,
  CityButton: ({ city }: any) => <button>{city ?? "accessories.city.pick"}</button>,
  Segmented: ({ values, labelPrefix, onPick }: any) => (
    <>{values.map((value: string) => <button key={value} onClick={() => onPick(value)}>{`${labelPrefix}.${value}`}</button>)}</>
  ),
}));
vi.mock("../CityModal", () => ({ openCityModal: vi.fn() }));
vi.mock("../editorRoute", () => ({ openEditor: vi.fn() }));
vi.mock("../../navigation/showModal", () => ({ showModal: (element: unknown) => { modal.last = element; } }));
vi.mock("../../navigation/refocusWhenRemoved", () => ({ useRefocusWhenRemoved: () => undefined, focusControl: () => false }));

import { sceneOf } from "./designs";

// The list of designs is kept inside the module the menu reads it from, so the test has to forget
// it through that very copy.
let forgetEInkDesigns: typeof import("./designs").forgetEInkDesigns;
// The menu and the queue its writes go through keep what they remember for as long as the module
// does: every test gets one of its own.
let EInkPanel: typeof import("./EInkPanel").EInkPanel;

const alpha: EInkDesign = { id: "aaaaaaaa", name: "Alpha", blocks: [{ type: "clock", x: 0, y: 0, w: 8, h: 4 }] };
const beta: EInkDesign = { id: "bbbbbbbb", name: "Beta", blocks: [{ type: "cover", x: 0, y: 0, w: 8, h: 16 }] };

const prefs = (over: Partial<EInkPrefs> = {}): EInkPrefs => ({
  enabled: true, mode: "auto", rotation: ["bonsai"], rotate_minutes: 45, follow_game: true, notebook: true,
  // A look of its own, not Surprise: what is on the panel must not depend on the hour of the test.
  sleep: "bonsai", city: null, design: "aaaaaaaa", style: "editorial", styles: {}, standby_face: "round",
  bonsai: { seed: 1, planted_at: 1, base_minutes: 10 }, ...over,
});

const state = (over: Partial<EInkState> = {}): EInkState => ({
  supported: true, bluetooth: "on", detected: true, remembered: true, rssi: -50, battery: 80, battery_at: 0,
  battery_source: "panel", battery_log: [], probe: "ready", busy_by: null, pending: null,
  last_push: { at: 1, ok: true, kind: "user", scene: sceneOf("composer", alpha, "editorial"), fast: true },
  writes: { last_hour: 1, last_day: 1 }, sleep_frame: false, shown: null, official_active: false,
  prefs: prefs(), ...over,
});

beforeEach(async () => {
  vi.clearAllMocks();
  vi.resetModules();
  ({ EInkPanel } = await import("./EInkPanel"));
  ({ forgetEInkDesigns } = await import("./designs"));
  forgetEInkDesigns();
  api.state.mockResolvedValue(state());
  api.list.mockResolvedValue({ designs: [alpha, beta] });
  engine.render.mockImplementation(async (_screen: string, _prefs: EInkPrefs, _now: number, _scale: number, design: EInkDesign | null) =>
    ({ bits: new Uint8Array(0), frame: new Uint8Array(0), complete: true, design: design ?? null }));
  api.setPrefs.mockImplementation(async (changes: Partial<EInkPrefs>) => ({ ok: true, ...state({ prefs: prefs(changes) }) }));
});
afterEach(cleanup);

const settle = async () => { await act(async () => { for (let turn = 0; turn < 4; turn++) await Promise.resolve(); }); };

/** A promise this test settles by hand, to hold a write exactly where it waits for the backend. */
function defer<T>(): { promise: Promise<T>; resolve: (value: T) => void } {
  let resolve = (value: T) => { void value; };
  const promise = new Promise<T>((settle_) => { resolve = settle_; });
  return { promise, resolve };
}

/** The gallery's own tile: the page on show wears the same name up in the card above it. */
const pick = async (label: string) => {
  const found = screen.getAllByText(label);
  fireEvent.click(found[found.length - 1]);
  await settle();
};

/** Opens the page and, where the gallery keeps it, the kind of page first. */
async function open(page = "eink.screen.clock", kind?: string) {
  render(<EInkPanel />);
  await settle();
  if (kind) await pick(kind);
  await pick(page);
}

/** The user's own designs live under their own kind in the gallery. */
async function openDesigns() {
  render(<EInkPanel />);
  await settle();
  await pick("eink.design.mine");
}

/** The big preview of the page on show: the gallery draws its thumbnails of the same page smaller. */
const preview = (): unknown[] | undefined => {
  const drawn = engine.render.mock.calls.filter((call) => call[3] === 1);
  return drawn[drawn.length - 1];
};

const sendIt = async () => {
  fireEvent.click(screen.getByText("eink.ui.show"));
  await settle();
};

describe("the looks offered under the gallery", () => {
  it("only tries a look on until the user shows it on the panel", async () => {
    await open("eink.screen.clock", "eink.ui.category.info");
    fireEvent.click(screen.getByText("eink.style.swiss"));
    await settle();
    expect(api.setPrefs, "nothing is kept and nothing is sent by looking").not.toHaveBeenCalled();
    expect(engine.show).not.toHaveBeenCalled();
    // The page on screen is already wearing it, though.
    expect(preview()?.[5]).toBe("swiss");
    await sendIt();
    expect(api.setPrefs).toHaveBeenCalledWith({ style: "swiss", styles: {} });
    expect(engine.show).toHaveBeenCalledWith("clock", expect.anything(), "user", null, "swiss");
  });

  it("lets go of every page when the look is for all of them", async () => {
    api.state.mockResolvedValue(state({ prefs: prefs({ styles: { clock: "retro", weather: "poster" } }) }));
    await open("eink.screen.clock", "eink.ui.category.info");
    fireEvent.click(screen.getByText("eink.style.swiss"));
    await sendIt();
    expect(api.setPrefs).toHaveBeenCalledWith({ style: "swiss", styles: {} });
  });

  it("keeps it for this page alone when the user says so, leaving the rest as they were", async () => {
    api.state.mockResolvedValue(state({ prefs: prefs({ style: "poster", styles: { weather: "negative" } }) }));
    await open("eink.screen.clock", "eink.ui.category.info");
    fireEvent.click(screen.getByLabelText("eink.ui.style.all"));
    await settle();
    fireEvent.click(screen.getByText("eink.style.retro"));
    await sendIt();
    expect(api.setPrefs).toHaveBeenCalledWith({ styles: { weather: "negative", clock: "retro" } });
    expect(api.setPrefs, "the look chosen for everything is not touched")
      .not.toHaveBeenCalledWith(expect.objectContaining({ style: expect.anything() }));
  });

  it("hands every page back to the panel when the user asks to be surprised", async () => {
    api.state.mockResolvedValue(state({ prefs: prefs({ style: "swiss", styles: { clock: "retro" } }) }));
    await open("eink.screen.clock", "eink.ui.category.info");
    fireEvent.click(screen.getByLabelText("eink.ui.style.all"));
    await settle();
    fireEvent.click(screen.getByText("eink.style.surprise"));
    await sendIt();
    expect(api.setPrefs).toHaveBeenCalledWith({ style: "surprise", styles: {} });
  });

  it("offers the clock faces only while the Standby look is the one on show, and tries them on too", async () => {
    await open("eink.screen.clock", "eink.ui.category.info");
    expect(screen.queryByText("eink.face.segments")).toBeNull();
    fireEvent.click(screen.getByText("eink.style.standby"));
    await settle();
    fireEvent.click(screen.getByText("eink.face.segments"));
    await settle();
    expect(api.setPrefs).not.toHaveBeenCalled();
    expect(preview()?.[1]).toMatchObject({ standby_face: "segments" });
    await sendIt();
    expect(api.setPrefs).toHaveBeenCalledWith({ standby_face: "segments" });
  });

  it("leaves the user's own designs out of it: their pieces carry their own faces", async () => {
    await openDesigns();
    expect(screen.queryByText("eink.style.swiss")).toBeNull();
  });

  it("keeps two settings written at once in the order they were asked for", async () => {
    // Both switches are turned off in a row; the first write answers last.
    const first = defer<unknown>();
    const second = defer<unknown>();
    api.setPrefs.mockImplementationOnce(() => first.promise as Promise<never>);
    api.setPrefs.mockImplementationOnce(() => second.promise as Promise<never>);
    render(<EInkPanel />);
    await settle();

    fireEvent.click(screen.getByLabelText("eink.ui.notebook"));
    await settle();
    fireEvent.click(screen.getByLabelText("eink.ui.followGame"));
    await settle();
    expect(api.setPrefs, "the second write waits for the first").toHaveBeenCalledTimes(1);

    first.resolve({ ok: true, ...state({ prefs: prefs({ notebook: false }) }) });
    await settle();
    expect(api.setPrefs).toHaveBeenCalledTimes(2);
    second.resolve({ ok: true, ...state({ prefs: prefs({ notebook: false, follow_game: false }) }) });
    await settle();

    expect(screen.getByLabelText("eink.ui.notebook").getAttribute("aria-pressed")).toBe("false");
    expect(screen.getByLabelText("eink.ui.followGame").getAttribute("aria-pressed")).toBe("false");
  });

  it("holds the newest answer when two polls cross each other", async () => {
    vi.useFakeTimers();
    try {
      const slow = defer<EInkState>();
      render(<EInkPanel />);
      await settle();

      // The first poll takes its time; the second leaves after it and answers first.
      api.state.mockImplementationOnce(() => slow.promise);
      await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
      api.state.mockResolvedValueOnce(state({ prefs: prefs({ notebook: false }) }));
      await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
      expect(screen.getByLabelText("eink.ui.notebook").getAttribute("aria-pressed")).toBe("false");

      slow.resolve(state({ prefs: prefs({ notebook: true }) }));
      await settle();
      expect(screen.getByLabelText("eink.ui.notebook").getAttribute("aria-pressed"),
        "the older answer does not put the panel back as it was").toBe("false");
    } finally {
      vi.useRealTimers();
    }
  });

  it("stops saying a setting could not be kept once one is", async () => {
    api.setPrefs.mockResolvedValueOnce({ ok: false, error: "read-only" });
    render(<EInkPanel />);
    await settle();
    fireEvent.click(screen.getByLabelText("eink.ui.notebook"));
    await settle();
    expect(screen.getByText("eink.ui.saveFailed")).toBeTruthy();

    fireEvent.click(screen.getByLabelText("eink.ui.notebook"));
    await settle();
    expect(screen.queryByText("eink.ui.saveFailed"), "the warning belongs to that one write").toBeNull();
  });

  it("drops a poll that left while a setting was being written", async () => {
    vi.useFakeTimers();
    try {
      const write = defer<unknown>();
      const poll = defer<EInkState>();
      render(<EInkPanel />);
      await settle();

      // The user turns a switch off and the backend takes its time.
      api.setPrefs.mockImplementationOnce(() => write.promise as Promise<never>);
      fireEvent.click(screen.getByLabelText("eink.ui.notebook"));
      await settle();

      // The menu's own poll leaves while that write is still in flight, and answers after it.
      api.state.mockImplementationOnce(() => poll.promise);
      await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
      write.resolve({ ok: true, ...state({ prefs: prefs({ notebook: false }) }) });
      await settle();
      poll.resolve(state({ prefs: prefs({ notebook: true }) }));
      await settle();

      expect(screen.getByLabelText("eink.ui.notebook").getAttribute("aria-pressed"),
        "what the user asked for is what the menu shows").toBe("false");
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not let an older answer put a setting back as it was", async () => {
    vi.useFakeTimers();
    try {
      // The poll that is already on its way when the user turns something on answers afterwards.
      let answer = (value: EInkState) => { void value; };
      render(<EInkPanel />);
      await act(async () => { await Promise.resolve(); await Promise.resolve(); });
      api.state.mockImplementationOnce(() => new Promise((resolve) => { answer = resolve; }));
      await act(async () => { await vi.advanceTimersByTimeAsync(3000); });

      api.setPrefs.mockResolvedValueOnce({ ok: true, ...state({ prefs: prefs({ notebook: false }) }) });
      fireEvent.click(screen.getByLabelText("eink.ui.notebook"));
      await act(async () => { await Promise.resolve(); await Promise.resolve(); });
      expect(screen.getByLabelText("eink.ui.notebook").getAttribute("aria-pressed")).toBe("false");

      answer(state({ prefs: prefs({ notebook: true }) }));
      await act(async () => { await Promise.resolve(); await Promise.resolve(); });
      expect(screen.getByLabelText("eink.ui.notebook").getAttribute("aria-pressed"),
        "the poll from before the change is dropped").toBe("false");
    } finally {
      vi.useRealTimers();
    }
  });

  it("asks the panel what Surprise would wear, not what the page is wearing now", async () => {
    api.state.mockResolvedValue(state({ prefs: prefs({ style: "poster", styles: { clock: "retro" } }) }));
    await open("eink.screen.clock", "eink.ui.category.info");
    expect(preview()?.[5]).toBe("retro");
    fireEvent.click(screen.getByText("eink.style.surprise"));
    await settle();
    // The look it had kept for this page has just been let go of: the panel chooses again.
    expect(preview()?.[5]).toBe("editorial");
  });

  it("offers to show the page again once a different look is tried on it", async () => {
    // The clock, in the look it was sent in, is what the plate is showing.
    api.state.mockResolvedValue(state({ last_push: { at: 1, ok: true, kind: "user", fast: true, scene: sceneOf("clock", null, "editorial") } }));
    await open("eink.screen.clock", "eink.ui.category.info");
    expect(screen.getByText("eink.ui.shown")).toBeTruthy();
    fireEvent.click(screen.getByText("eink.style.swiss"));
    await settle();
    expect(screen.queryByText("eink.ui.shown"), "a look tried on is not the one on the plate").toBeNull();
    expect(screen.getByText("eink.ui.show")).toBeTruthy();
  });

  it("writes the clock face only when the Standby look is the one going up", async () => {
    await open("eink.screen.clock", "eink.ui.category.info");
    fireEvent.click(screen.getByText("eink.style.standby"));
    await settle();
    fireEvent.click(screen.getByText("eink.face.segments"));
    await settle();
    fireEvent.click(screen.getByText("eink.style.swiss"));
    await settle();
    await sendIt();
    expect(api.setPrefs).not.toHaveBeenCalledWith(expect.objectContaining({ standby_face: expect.anything() }));
    expect(api.setPrefs).toHaveBeenCalledWith({ style: "swiss", styles: {} });
  });

  it("keeps what was tried on when the plate would not take it", async () => {
    engine.show.mockResolvedValueOnce("failed");
    await open("eink.screen.clock", "eink.ui.category.info");
    fireEvent.click(screen.getByText("eink.style.swiss"));
    await sendIt();
    expect(screen.getByText("eink.ui.show"), "the page is not on the plate").toBeTruthy();
    expect(preview()?.[5], "and still wears the look that was chosen").toBe("swiss");
  });
});

describe("the designs row of the quick access menu", () => {
  it("knows that another design is not the one on the faceplate", async () => {
    await openDesigns();
    expect(screen.getByText("eink.ui.shown")).toBeTruthy();
    fireEvent.click(screen.getByText("Beta"));
    await settle();
    // Both designs are the "composer" screen: only the frame's own name tells them apart.
    expect(screen.queryByText("eink.ui.shown")).toBeNull();
    expect(screen.getByText("eink.ui.show")).toBeTruthy();
  });

  it("only looks at a design: nothing is kept and nothing is drawn on the plate", async () => {
    await openDesigns();
    fireEvent.click(screen.getByText("Beta"));
    await settle();
    expect(api.setPrefs, "the design it shows is written down by «Mostrar en la placa»").not.toHaveBeenCalled();
    expect(engine.repaint).not.toHaveBeenCalled();
    expect(engine.show).not.toHaveBeenCalled();
  });

  it("marks the design that is on the plate, whichever one is being looked at", async () => {
    await openDesigns();
    fireEvent.click(screen.getByText("Beta"));
    await settle();
    const dots = screen.getAllByLabelText("eink.ui.badge.onPanel");
    expect(dots, "the dot stays with Alpha, the one that was sent").toHaveLength(1);
    expect(dots[0].parentElement?.textContent).toBe("Alpha");
  });

  it("says so when a design could not be thrown away, and keeps it", async () => {
    api.remove.mockResolvedValue({ ok: false, error: "disk" });
    await openDesigns();
    fireEvent.click(screen.getByLabelText("options:design:aaaaaaaa"));
    await act(async () => { await (modal.last as { props: { onConfirm: () => void } }).props.onConfirm(); });
    await settle();
    expect(screen.getByText("eink.design.deleteFailed")).toBeTruthy();
    expect(screen.getAllByText("Alpha").length, "the design is still in the list").toBeGreaterThan(0);
  });

  it("waits for the design it just chose to be stored before sending it", async () => {
    await openDesigns();
    let store = (value: unknown) => { void value; };
    api.setPrefs.mockImplementationOnce(() => new Promise((resolve) => { store = resolve; }));
    fireEvent.click(screen.getByText("Beta"));
    await settle();
    fireEvent.click(screen.getByText("eink.ui.show"));
    await settle();
    expect(engine.show).not.toHaveBeenCalled();
    store({ ok: true, ...state({ prefs: prefs({ design: beta.id }) }) });
    await settle();
    expect(api.setPrefs).toHaveBeenCalledWith({ design: beta.id });
    expect(engine.show).toHaveBeenCalledWith("composer", expect.objectContaining({ design: beta.id }), "user",
      expect.objectContaining({ id: beta.id }), "editorial");
  });

  it("draws the preview again when the design itself changed", async () => {
    vi.useFakeTimers();
    try {
      await openDesigns();
      // Only the big preview: the gallery draws its thumbnails of the same page at a third of the size.
      const previews = () => engine.render.mock.calls.filter((call) => call[0] === "composer" && call[3] === 1);
      const drawn = () => previews().length;
      const before = drawn();
      // The same design, edited elsewhere: the minute has not changed and neither have the settings.
      api.list.mockResolvedValue({ designs: [{ ...alpha, blocks: [...alpha.blocks, { type: "line", x: 0, y: 6, w: 8, h: 1 }] }, beta] });
      forgetEInkDesigns();
      // A few turns of the poll: the list is fetched, the row re-renders and the page is drawn again.
      for (let turn = 0; turn < 5 && drawn() <= before; turn++) {
        await act(async () => { await vi.advanceTimersByTimeAsync(3500); });
        await settle();
      }
      expect(drawn()).toBeGreaterThan(before);
      expect(previews()[drawn() - 1][4]).toMatchObject({ blocks: [{ type: "clock" }, { type: "line" }] });
    } finally {
      vi.useRealTimers();
    }
  });
});
