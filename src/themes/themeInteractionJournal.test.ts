// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from "vitest";
import { beginThemeObservation, configureThemeInteractionJournal } from "./themeInteractionJournal";

afterEach(() => vi.restoreAllMocks());

it("observes the first returning Home frame after saving Duo settings without a Steam window", async () => {
  vi.useFakeTimers();
  const entries: Record<string, unknown>[] = [];
  let ready = false;
  const stop = configureThemeInteractionJournal(
    () => ready ? [{ surface: "main", doc: document }] : [],
    async (_, __, detail) => { entries.push(JSON.parse(detail)); },
  );
  try {
    beginThemeObservation("saving", "hooandee-duo")!(true);
    expect(entries[0]).toMatchObject({ windowMissing: true });
    ready = true;
    await vi.advanceTimersByTimeAsync(600);
    expect(entries.find(e => e.phase === "frame")).toMatchObject({ surface: "main", settings: "absent" });
  } finally { stop(); vi.useRealTimers(); }
});

it("records a delivered Steam button and the subsequent focus readback once without consuming input", () => {
  const frames = new Map<number, FrameRequestCallback>();
  let next = 0;
  vi.spyOn(window, "requestAnimationFrame").mockImplementation((cb) => { frames.set(++next, cb); return next; });
  vi.spyOn(window, "cancelAnimationFrame").mockImplementation((id) => { frames.delete(id); });
  const button = document.createElement("button");
  document.body.appendChild(button);
  const entries: Record<string, unknown>[] = [];
  const stop = configureThemeInteractionJournal(() => [{ doc: document, surface: "main" }], async (_area, _action, detail) => {
    entries.push(JSON.parse(detail));
  });
  try {
    const complete = beginThemeObservation("installing")!;
    const press = () => button.dispatchEvent(new CustomEvent("vgp_onbuttondown", { bubbles: true, cancelable: true }));
    press();
    complete(true);
    frames.get(1)!(0);
    button.addEventListener("vgp_onbuttondown", () => button.focus(), { once: true });
    expect(press()).toBe(true);
    press();
    frames.get(2)!(1);
    press();
    expect(entries.map((entry) => entry.phase)).toEqual(["started", "completed", "frame", "input", "input_frame"]);
    expect(entries[4]).toMatchObject({ attempt: 1, operation: "installing", surface: "main", focusChanged: true });
    expect(frames.size).toBe(0);
  } finally {
    stop();
    button.remove();
  }
});

it("drops observers on expiry, replacement and dismount, including a late operation result", () => {
  vi.useFakeTimers();
  const phases: string[] = [];
  const stop = configureThemeInteractionJournal(() => [{ doc: document, surface: "qam" }], async (_area, _action, detail) => {
    phases.push(JSON.parse(detail).phase);
  });
  try {
    beginThemeObservation("activating")!(true);
    vi.advanceTimersByTime(120_001);
    document.dispatchEvent(new Event("vgp_onbuttondown"));
    const previous = beginThemeObservation("installing")!;
    const late = beginThemeObservation("activating")!;
    previous(true);
    late(false);
    const pending = beginThemeObservation("installing")!;
    stop();
    pending(true);
    expect(phases.filter((p) => p === "completed")).toHaveLength(1);
    expect(phases).toContain("failed");
    expect(phases).toContain("expired");
    expect(phases).not.toContain("input");
  } finally {
    stop();
    vi.useRealTimers();
  }
});

// PDC-AHYE: each activation was undone by the next press ~2 s later, with no record of which theme
// it was nor whether CSS Loader had painted anything yet.
it("records the theme, the toggle direction and CSS Loader styles present at each step", () => {
  const frames = new Map<number, FrameRequestCallback>();
  let next = 0;
  vi.spyOn(window, "requestAnimationFrame").mockImplementation((cb) => { frames.set(++next, cb); return next; });
  vi.spyOn(window, "cancelAnimationFrame").mockImplementation((id) => { frames.delete(id); });
  const styles: HTMLStyleElement[] = [];
  const paint = () => {
    const style = document.createElement("style");
    style.className = "css-loader-style";
    document.head.appendChild(style);
    styles.push(style);
  };
  const entries: Record<string, unknown>[] = [];
  const stop = configureThemeInteractionJournal(() => [{ doc: document, surface: "main" }], async (_area, _action, detail) => {
    entries.push(JSON.parse(detail));
  });
  try {
    paint();
    beginThemeObservation("activating", "hooandee-loop")!(true);
    frames.get(1)!(0);
    paint();
    document.dispatchEvent(new CustomEvent("vgp_onbuttondown"));
    beginThemeObservation("deactivating", "hooandee-loop");

    expect(entries.map(({ operation, theme, phase, styles: count }) => ({ operation, theme, phase, styles: count }))).toEqual([
      { operation: "activating", theme: "hooandee-loop", phase: "started", styles: 1 },
      { operation: "activating", theme: "hooandee-loop", phase: "completed", styles: undefined },
      { operation: "activating", theme: "hooandee-loop", phase: "frame", styles: 1 },
      { operation: "activating", theme: "hooandee-loop", phase: "input", styles: 2 },
      { operation: "deactivating", theme: "hooandee-loop", phase: "started", styles: 2 },
    ]);
  } finally {
    stop();
    styles.forEach((style) => style.remove());
  }
});

it("distinguishes a live focus change from a hidden Duo Home across the update and its settled frame", () => {
  vi.useFakeTimers();
  const native = document.createElement("section");
  native.id = "Main";
  native.innerHTML = `
    <div role="list" class="ReactVirtualized__Grid__innerScrollContainer">
      <div role="listitem" data-id="outside"></div>
      <div role="listitem" data-id="visible"></div>
    </div>
  `;
  const home = document.createElement("div");
  home.setAttribute("data-pdc-hyb-home", "");
  const button = document.createElement("button");
  home.append(button);
  native.append(home);
  document.body.append(native);
  const [outside, nativeItem] = native.querySelectorAll("[role=listitem]");
  vi.spyOn(outside, "getBoundingClientRect").mockReturnValue(new DOMRect(-200, 10, 100, 150));
  for (const element of [home, nativeItem, button]) {
    vi.spyOn(element, "getBoundingClientRect").mockReturnValue(new DOMRect(10, 10, 200, 150));
  }
  const entries: Record<string, unknown>[] = [];
  const stop = configureThemeInteractionJournal(() => [{ doc: document, surface: "main" }], async (_area, _action, detail) => {
    entries.push(JSON.parse(detail));
  });
  const stateAt = (phase: string) => entries.find((entry) => entry.phase === phase);
  try {
    // The LCD report shows an active update, then a completed install and a focus change.
    const complete = beginThemeObservation("installing", "hooandee-duo")!;
    home.remove();
    complete.checkpoint("preparing");
    complete.checkpoint("reloading_css");
    home.style.opacity = "0";
    native.append(home);
    complete(true);
    vi.advanceTimersByTime(20);
    button.addEventListener("vgp_onbuttondown", () => button.focus(), { once: true });
    button.dispatchEvent(new CustomEvent("vgp_onbuttondown", { bubbles: true }));
    vi.advanceTimersByTime(20);
    expect(stateAt("preparing")).toMatchObject({ duoHome: "absent", steamHome: "visible" });
    expect(stateAt("reloading_css")).toMatchObject({ duoHome: "absent" });
    expect(stateAt("input_frame")).toMatchObject({ focusChanged: true, duoHome: "hidden", focus: "hidden" });
    home.remove();
    vi.advanceTimersByTime(4_000);
    expect(stateAt("settled")).toMatchObject({ duoHome: "absent", steamHome: "visible" });
  } finally {
    stop();
    native.remove();
    vi.useRealTimers();
  }
});
