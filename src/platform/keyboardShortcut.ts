const KEY = /^(?:[A-Z0-9]|F(?:[1-9]|1\d|2[0-4])|Space|Backspace|Enter|Tab|Insert|Delete|Home|End|PageUp|PageDown|Pause|Arrow(?:Up|Down|Left|Right)|Minus|Equal|BracketLeft|BracketRight|Backslash|Semicolon|Quote|Backquote|Comma|Period|Slash|Numpad\d)$/;

function shortcutOf(event: KeyboardEvent): string | undefined {
  const key = event.code.replace(/^(Key|Digit)/, "");
  if (!KEY.test(key)) return;
  return [event.ctrlKey && "Ctrl", (event.altKey || event.getModifierState?.("AltGraph")) && "Alt", event.shiftKey && "Shift", event.metaKey && "Meta", key].filter(Boolean).join("+");
}

export function validShortcut(value: unknown): value is string {
  if (typeof value !== "string") return false;
  return KEY.test(value.replace(/^(?:Ctrl\+)?(?:Alt\+)?(?:Shift\+)?(?:Meta\+)?/, ""));
}

export function recordShortcut(win: Window, finish: (shortcut?: string) => void, unsupported: () => void): () => void {
  const cancel = () => finish();
  const record = (event: KeyboardEvent) => {
    event.preventDefault();
    event.stopImmediatePropagation();
    if (event.repeat || /^(Control|Alt|Shift|Meta)(Left|Right)$/.test(event.code)) return;
    if (event.code === "Escape") return cancel();
    const shortcut = shortcutOf(event);
    if (shortcut) finish(shortcut);
    else unsupported();
  };
  win.addEventListener("keydown", record, true);
  win.addEventListener("blur", cancel);
  const timer = win.setTimeout(cancel, 15000);
  return () => {
    win.removeEventListener("keydown", record, true);
    win.removeEventListener("blur", cancel);
    win.clearTimeout(timer);
  };
}
