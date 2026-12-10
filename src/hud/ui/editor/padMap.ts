import { GamepadButton } from "@decky/ui";

export type PadCommand = "previous" | "next" | "undo" | "redo" | "background" | "zoom" | "panel";

/** Buttons the whole editor answers to, wherever the focus is; A, B and the d-pad belong to the canvas. */
export function padCommand(button: number): PadCommand | null {
  switch (button) {
    case GamepadButton.BUMPER_LEFT: return "previous";
    case GamepadButton.BUMPER_RIGHT: return "next";
    case GamepadButton.TRIGGER_LEFT: return "undo";
    case GamepadButton.TRIGGER_RIGHT: return "redo";
    case GamepadButton.SELECT: return "background";
    case GamepadButton.LSTICK_CLICK: return "zoom";
    case GamepadButton.RSTICK_CLICK: return "panel";
    default: return null;
  }
}
