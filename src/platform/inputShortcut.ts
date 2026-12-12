const KEY = /^(?:[A-Z0-9]|F(?:[1-9]|1\d|2[0-4])|Space|Backspace|Enter|Tab|Insert|Delete|Home|End|PageUp|PageDown|Pause|Arrow(?:Up|Down|Left|Right)|Minus|Equal|BracketLeft|BracketRight|Backslash|Semicolon|Quote|Backquote|Comma|Period|Slash|Numpad\d)$/;

function shortcutOf(event: KeyboardEvent): string | undefined {
  const key = event.code.replace(/^(Key|Digit)/, "");
  if (!KEY.test(key)) return;
  return [event.ctrlKey && "Ctrl", (event.altKey || event.getModifierState?.("AltGraph")) && "Alt", event.shiftKey && "Shift", event.metaKey && "Meta", key].filter(Boolean).join("+");
}

const BUTTON = /^(?:[ABCXYZ]|[LR][1-5]|Up|Down|Left|Right|View|Menu|Steam|Legion|Guide|QAM|LeftPad|RightPad|[MY][1-3]|Extra(?:[1-9]|[1-3]\d|40))$/;

export type PadAction = "start" | "stop" | "keyboard";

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
  pad: (action: PadAction) => Promise<string | null>,
  finish: (shortcut?: string) => void,
  unsupported: (reason: "unsupported" | "noPad") => void,
): () => void {
  let active = true;
  let hold: number | undefined;
  recording = true;
  const done = (shortcut?: string) => {
    if (!active) return;
    active = false;
    finish(shortcut);
  };
  const cancel = () => done();
  const block = (event: Event) => {
    event.preventDefault();
    event.stopImmediatePropagation();
  };
  const record = async (event: KeyboardEvent) => {
    block(event);
    if (event.repeat || /^(Control|Alt|Shift|Meta)(Left|Right)$/.test(event.code)) return;
    // Steam Input can send a mapped keystroke before the physical buttons are released.
    if (recording && await pad("keyboard").catch(() => null) === "busy") return;
    if (!active) return;
    if (event.code === "Escape") return cancel();
    const shortcut = shortcutOf(event);
    if (shortcut) done(shortcut);
    else unsupported("unsupported");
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
  void pad("start").catch(() => "unavailable").then((value) => {
    if (!active) return;
    if (value === "unavailable") {
      release();
      unsupported("noPad");
    } else if (validShortcut(value) && value.startsWith("Pad:")) done(value);
  });
  win.addEventListener("keydown", record, true);
  win.addEventListener("blur", cancel);
  const timer = win.setTimeout(cancel, 15000);
  return () => {
    active = false;
    release();
    void pad("stop").catch(() => {});
    win.removeEventListener("keydown", record, true);
    win.removeEventListener("blur", cancel);
    win.clearTimeout(timer);
  };
}
