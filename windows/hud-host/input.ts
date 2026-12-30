import { nextPoint, type Direction } from "../../src/platform/directional";
import { isRecordingShortcut, type PadInput } from "../../src/platform/inputShortcut";
import { activeSurface, GamepadButton, sendButton } from "./deckyUi";

const { OK, CANCEL, OPTIONS, SECONDARY, BUMPER_LEFT, BUMPER_RIGHT, TRIGGER_LEFT, TRIGGER_RIGHT,
  SELECT, START, LSTICK_CLICK, RSTICK_CLICK, DIR_UP, DIR_DOWN, DIR_LEFT, DIR_RIGHT } = GamepadButton;
const gamepadButtons = [OK, CANCEL, SECONDARY, OPTIONS, BUMPER_LEFT, BUMPER_RIGHT, TRIGGER_LEFT,
  TRIGGER_RIGHT, SELECT, START, LSTICK_CLICK, RSTICK_CLICK, DIR_UP, DIR_DOWN, DIR_LEFT, DIR_RIGHT];
const directions: Record<number, Direction | undefined> = { [DIR_UP]: "up", [DIR_DOWN]: "down", [DIR_LEFT]: "left", [DIR_RIGHT]: "right" };
const arrows: Record<string, number | undefined> = { ArrowUp: DIR_UP, ArrowDown: DIR_DOWN, ArrowLeft: DIR_LEFT, ArrowRight: DIR_RIGHT };
const focusable = "button, input, select, textarea, [tabindex='0']";
const usable = (node: HTMLElement) => !node.matches(":disabled, [aria-disabled=true]") && !node.closest("[inert]") && node.getClientRects().length > 0;
const stops = (surface: HTMLElement) => [...surface.querySelectorAll<HTMLElement>(focusable)].filter(usable);

function moveFocus(target: HTMLElement, surface: HTMLElement, direction: Direction) {
  const elements = stops(surface);
  const point = (element: HTMLElement, code: string) => {
    const { left, top, width, height } = element.getBoundingClientRect();
    return { code, x: left + width / 2, y: top + height / 2 };
  };
  const id = nextPoint(point(target, String(elements.indexOf(target))), elements.map((node, at) => point(node, String(at))), direction);
  if (id !== null) elements[Number(id)].focus();
}

export function startInput(close: () => void) {
  function dispatch(button: number) {
    const surface = activeSurface();
    const focused = document.activeElement;
    const target = focused instanceof HTMLElement && surface.contains(focused) ? focused : null;
    if (button === CANCEL) {
      if (!sendButton(target ?? surface, button)) close();
      return;
    }
    if (!target) { stops(surface)[0]?.focus(); return; }
    if (sendButton(target, button)) return;
    const direction = directions[button];
    if (direction) moveFocus(target, surface, direction);
    else if (button === OK) {
      if (target.matches("input, select, textarea")) target.focus();
      else target.click();
    }
  }

  window.addEventListener("keydown", (event) => {
    if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
    const target = event.target instanceof HTMLElement ? event.target : document.activeElement as HTMLElement;
    const surface = activeSurface();
    if (event.key === "Tab" && surface.matches("[role=dialog], .hud-modal-layer")) {
      // The shared editor footer uses tabindex=-1 for actions bound to controller buttons.
      const controls = [...surface.querySelectorAll<HTMLElement>(`${focusable}, [role=toolbar] [role=button]`)].filter(usable);
      const index = controls.indexOf(target);
      event.preventDefault();
      if (event.shiftKey) (index <= 0 ? controls.at(-1) : controls[index - 1])?.focus();
      else (controls[index + 1] ?? controls[0])?.focus();
      return;
    }
    if (target?.matches("input, textarea, select") && event.key !== "Escape") return;
    const button = arrows[event.key] ?? (event.key === "Escape" ? CANCEL
      : (event.key === "Enter" || event.key === " ") && !target?.matches("button") ? OK : undefined);
    if (button !== undefined) { event.preventDefault(); dispatch(button); }
  });

  let previous = new Map<number, number>();
  const poll = (now: number) => {
    const current = new Map<number, number>();
    if (document.hasFocus() && !isRecordingShortcut()) {
      for (const pad of navigator.getGamepads?.() ?? []) {
        if (pad?.mapping !== "standard") continue;
        gamepadButtons.forEach((button, index) => {
          if (!pad.buttons[index]?.pressed || current.has(button)) return;
          const repeat = previous.get(button);
          if (repeat === undefined || (directions[button] && repeat <= now)) {
            dispatch(button);
            current.set(button, now + (repeat === undefined ? 340 : 100));
          } else current.set(button, repeat);
        });
      }
    }
    previous = current;
    requestAnimationFrame(poll);
  };
  requestAnimationFrame(poll);
}

const padNames = ["A", "B", "X", "Y", "L1", "R1", "L2", "R2", "View", "Menu", "L3", "R3", "Up", "Down", "Left", "Right"];
let finishRecording: ((value: string | null) => void) | null = null;
let previewRecording: ((value: string) => void) | null = null;
let bestChord = "";
let heldCount = 0;
let startFrame = 0;
const macroDown = new Set<string>();

let macroRecording: ((active: boolean) => void) | undefined;

// The host makes the ROG Ally's M1 and M2 send F17 and F18 while a shortcut is being recorded.
export function readMacroButtons(onRecording: (active: boolean) => void) {
  macroRecording = onRecording;
  const names: Record<string, string | undefined> = { F17: "M1", F18: "M2" };
  for (const type of ["keydown", "keyup"] as const) window.addEventListener(type, (event) => {
    const name = names[event.code];
    if (!name) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (type === "keydown") macroDown.add(name);
    else macroDown.delete(name);
  }, true);
  window.addEventListener("blur", () => macroDown.clear());
}

export const shortcutPad: PadInput = {
  onPadPreview(listener) {
    previewRecording = listener;
    return () => { previewRecording = null; };
  },
  async recordPad(action) {
    if (action === "keyboard") return bestChord ? "busy" : null;
    if (action === "stop") {
      cancelAnimationFrame(startFrame);
      finishRecording?.(null);
      finishRecording = null;
      bestChord = "";
      heldCount = 0;
      macroDown.clear();
      macroRecording?.(false);
      return null;
    }
    const pads = () => [...(navigator.getGamepads?.() ?? [])].filter((pad) => pad?.mapping === "standard");
    if (!pads().length && !macroRecording) return "unavailable";
    macroRecording?.(true);
    return new Promise((resolve) => {
      finishRecording = resolve;
      let armed = false;
      let cancelAt = 0;
      const poll = (now: number) => {
        const chords = pads().map((pad) => padNames.filter((_, index) => pad?.buttons[index]?.pressed));
        const pressed = [...macroDown, ...(chords.sort((left, right) => right.length - left.length)[0] ?? [])];
        if (!pressed.length && bestChord) {
          finishRecording = null;
          resolve(bestChord);
          return;
        }
        if (!pressed.length) armed = true;
        if (armed && pressed.length) {
          const chord = `Pad:${pressed.join("+")}`;
          if (pressed.length >= heldCount) { heldCount = pressed.length; bestChord = chord; }
          previewRecording?.(bestChord);
          if (pressed.length === 1 && pressed[0] === "B" && heldCount === 1) {
            cancelAt ||= now + 1200;
            if (now >= cancelAt) {
              window.dispatchEvent(new KeyboardEvent("keydown", { code: "Escape", cancelable: true }));
              return;
            }
          } else cancelAt = 0;
        }
        startFrame = requestAnimationFrame(poll);
      };
      startFrame = requestAnimationFrame(poll);
    });
  },
};
