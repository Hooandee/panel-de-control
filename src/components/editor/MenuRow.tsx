import { Menu, MenuItem, showContextMenu } from "@decky/ui";
import { ReactNode, useRef } from "react";
import { LuChevronDown } from "react-icons/lu";

import { focusControl } from "../../navigation/refocusWhenRemoved";
import { theme } from "../../theme";
import { ListRow } from "./ListRow";

export interface MenuOption<T extends string> {
  value: T;
  label: string;
  /** What the choice looks like (a shape, a font, a style), drawn before its name. */
  preview?: ReactNode;
  /** Shown but not pickable (a sensor this machine lacks). */
  disabled?: boolean;
}

/**
 * One row that opens Steam's context menu with the choices: the name, the current value at the right. Themes place
 * and paint that menu as their own dropdown. Without `value` it is a menu of actions. The previews are rendered in
 * the menu's own React root, so they take everything they need as props.
 */
export function MenuRow<T extends string>({ label, value, options, onPick, leading, note }: {
  label: string;
  value?: T | null;
  options: MenuOption<T>[];
  onPick: (value: T) => void;
  leading?: ReactNode;
  note?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const current = options.find((option) => option.value === value);
  const open = () => {
    const opener = box.current?.querySelector<HTMLElement>(".DialogButton") ?? box.current;
    if (!opener) return;
    let menu: ReturnType<typeof showContextMenu> | undefined;
    // Back to the row it came from: with the menu gone Steam can land on whatever is nearest.
    const done = () => {
      menu?.Hide();
      const win = opener.ownerDocument.defaultView ?? window;
      win.setTimeout(() => { if (!opener.classList.contains("gpfocus")) focusControl(opener); }, 0);
    };
    menu = showContextMenu(
      <Menu label={label} onCancel={done}>
        {options.map((option) => (
          <MenuItem key={option.value} selected={option.value === value} disabled={option.disabled} onSelected={() => { if (option.disabled) return; done(); if (option.value !== value) onPick(option.value); }}>
            {option.preview
              ? <span style={{ display: "flex", alignItems: "center", gap: theme.space.md }}>{option.preview}<span>{option.label}</span></span>
              : option.label}
          </MenuItem>
        ))}
      </Menu>,
      opener,
    );
  };
  return (
    <div ref={box}>
      <ListRow label={label} note={note} ariaLabel={current ? `${label}: ${current.label}` : label} leading={leading} onPick={open}
        trailing={(
          <span style={{ display: "flex", alignItems: "center", gap: theme.space.sm, minWidth: 0, color: theme.ev.textMuted, fontSize: theme.ev.fontBody }}>
            {current && <span style={{ minWidth: 0, maxWidth: 160, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{current.label}</span>}
            <LuChevronDown aria-hidden />
          </span>
        )} />
    </div>
  );
}
