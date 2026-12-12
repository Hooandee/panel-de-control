const KEY = /^(?:[A-Z0-9]|F(?:[1-9]|1\d|2[0-4])|Space|Backspace|Enter|Tab|Insert|Delete|Home|End|PageUp|PageDown|Pause|Arrow(?:Up|Down|Left|Right)|Minus|Equal|BracketLeft|BracketRight|Backslash|Semicolon|Quote|Backquote|Comma|Period|Slash|Numpad\d)$/;

function shortcutOf(event: KeyboardEvent): string | undefined {
  const key = event.code.replace(/^(Key|Digit)/, "");
  if (!KEY.test(key)) return;
  return [...modifiers(event), key].join("+");
}

function modifiers(event: KeyboardEvent) {
  return [event.ctrlKey && "Ctrl", (event.altKey || event.getModifierState?.("AltGraph")) && "Alt", event.shiftKey && "Shift", event.metaKey && "Meta"].filter(Boolean);
}

const BUTTON = /^(?:[ABCXYZ]|[LR][1-5]|Up|Down|Left|Right|View|Menu|Steam|Legion|Guide|QAM|LeftPad|RightPad|[MY][1-3]|Extra(?:[1-9]|[1-3]\d|40))$/;

export type PadAction = "start" | "stop" | "keyboard";

export interface PadInput {
  recordPad(action: PadAction): Promise<string | null>;
  onPadPreview(handler: (chord: string) => void): (() => void) | undefined;
}

let recording = false;
export const isRecordingShortcut = () => recording;
export function validShortcut(value: unknown): value is string {
  if (typeof value !== "string" || value.length > 160) return false;
  if (value.startsWith("Pad:")) {
    const keys = value.slice(4).split("+");
    return keys.length === new Set(keys).size && keys.every((key) => BUTTON.test(key));
  }
  return KEY.test(value.replace(/^(?:Ctrl\+)?(?:Alt\+)?(?:Shift\+)?(?:Meta\+)?/, ""));
}

export function recordShortcut(
  win: Window,
  pad: PadInput,
  finish: (shortcut?: string, reason?: "timeout") => void,
  unsupported: (reason: "unsupported" | "noPad") => void,
  preview: (value: string) => void,
): () => void {
  let active = true;
  let hold: number | undefined;
  recording = true;
  const done = (shortcut?: string, reason?: "timeout") => {
    if (!active) return;
    active = false;
    finish(shortcut, reason);
  };
  const cancel = () => done();
  const block = (event: Event) => {
    event.preventDefault();
    event.stopImmediatePropagation();
  };
  let held: { code: string; shortcut: string } | undefined;
  let physical = false;
  const stopPreview = pad.onPadPreview((chord) => {
    if (!active) return;
    held = undefined;
    physical = !!chord;
    preview(chord);
  });
  const modifier = /^(Control|Alt|Shift|Meta)(Left|Right)$/;
  const record = async (event: KeyboardEvent) => {
    block(event);
    if (event.repeat || (physical && event.code !== "Escape")) return;
    if (modifier.test(event.code)) {
      if (!held) preview(modifiers(event).join("+"));
      return;
    }
    if (event.type === "keydown" && event.code !== "Escape") {
      if (held) return;
      const shortcut = shortcutOf(event);
      if (!shortcut) return unsupported("unsupported");
      held = { code: event.code, shortcut };
      preview(shortcut);
      return;
    }
    if (event.type === "keyup" && event.code !== held?.code) return;
    if (recording && await pad.recordPad("keyboard").catch(() => null) === "busy") {
      held = undefined;
      return;
    }
    if (event.code === "Escape") cancel();
    else if (!physical && held) done(held.shortcut);
  };
  const navigate = (event: Event) => {
    block(event);
    if ((event as CustomEvent).detail?.button !== 2) return;
    if (event.type === "vgp_onbuttondown") hold ??= win.setTimeout(cancel, 1200);
    if (event.type === "vgp_onbuttonup") {
      win.clearTimeout(hold);
      hold = undefined;
    }
  };
  const navigation = ["vgp_onbuttondown", "vgp_onbuttonup", "vgp_ondirection"];
  const release = () => {
    recording = false;
    win.clearTimeout(hold);
    for (const event of navigation) win.document.removeEventListener(event, navigate, true);
  };
  for (const event of navigation) win.document.addEventListener(event, navigate, true);
  void pad.recordPad("start").catch(() => "unavailable").then((value) => {
    if (!active) return;
    if (value === "unavailable") {
      release();
      if (physical) preview("");
      physical = false;
      unsupported("noPad");
    } else if (validShortcut(value) && value.startsWith("Pad:")) done(value);
  });
  win.addEventListener("keydown", record, true);
  win.addEventListener("keyup", record, true);
  win.addEventListener("blur", cancel);
  const timer = win.setTimeout(() => done(undefined, "timeout"), 15000);
  return () => {
    active = false;
    release();
    stopPreview?.();
    void pad.recordPad("stop").catch(() => {});
    win.removeEventListener("keydown", record, true);
    win.removeEventListener("keyup", record, true);
    win.removeEventListener("blur", cancel);
    win.clearTimeout(timer);
  };
}
