const KEY = /^(?:[A-Z0-9]|F(?:[1-9]|1\d|2[0-4])|Space|Backspace|Enter|Tab|Insert|Delete|Home|End|PageUp|PageDown|Pause|Arrow(?:Up|Down|Left|Right)|Minus|Equal|BracketLeft|BracketRight|Backslash|Semicolon|Quote|Backquote|Comma|Period|Slash|Numpad\d)$/;

export function shortcutOf(event: KeyboardEvent): string | undefined {
  const key = event.code.replace(/^(Key|Digit)/, "");
  if (!KEY.test(key)) return;
  return [event.ctrlKey && "Ctrl", event.altKey && "Alt", event.shiftKey && "Shift", event.metaKey && "Meta", key].filter(Boolean).join("+");
}

export function validShortcut(value: unknown): value is string {
  if (typeof value !== "string") return false;
  return KEY.test(value.replace(/^(?:Ctrl\+)?(?:Alt\+)?(?:Shift\+)?(?:Meta\+)?/, ""));
}
