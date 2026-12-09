import { Menu, MenuItem, showContextMenu } from "@decky/ui";
import { ReactNode, useRef } from "react";
import { LuChevronDown } from "react-icons/lu";

import { focusControl } from "../../navigation/refocusWhenRemoved";
import { theme } from "../../theme";
import { ListRow } from "./ListRow";

export interface MenuOption<T extends string> { value: T; label: string }

/**
 * One row that opens Steam's context menu with the choices, instead of a long list always open: the name, the current
 * value at the right. Themes place and paint that menu as their own dropdown. Without `value` it is a menu of actions.
 */
export function MenuRow<T extends string>({ label, value, options, onPick, leading }: {
  label: string;
  value?: T | null;
  options: MenuOption<T>[];
  onPick: (value: T) => void;
  leading?: ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  const current = options.find((option) => option.value === value)?.label;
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
          <MenuItem key={option.value} selected={option.value === value} onSelected={() => { done(); onPick(option.value); }}>{option.label}</MenuItem>
        ))}
      </Menu>,
      opener,
    );
  };
  return (
    <div ref={box}>
      <ListRow label={label} ariaLabel={current ? `${label}: ${current}` : label} leading={leading} onPick={open}
        trailing={(
          <span style={{ display: "flex", alignItems: "center", gap: theme.space.sm, color: theme.ev.textMuted, fontSize: theme.ev.fontBody }}>
            {current && <span style={{ maxWidth: 160, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{current}</span>}
            <LuChevronDown aria-hidden />
          </span>
        )} />
    </div>
  );
}
