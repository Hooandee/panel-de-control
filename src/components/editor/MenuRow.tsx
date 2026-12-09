import { Focusable } from "@decky/ui";
import { ReactNode, useLayoutEffect, useRef, useState } from "react";
import { LuChevronDown, LuChevronUp } from "react-icons/lu";

import { focusControl } from "../../navigation/refocusWhenRemoved";
import { theme } from "../../theme";
import { ListRow, RowList } from "./ListRow";

export interface MenuOption<T extends string> {
  value: T;
  label: string;
  /** What the choice looks like (a shape, a font), drawn before its name. */
  preview?: ReactNode;
}

/**
 * One row that opens its choices right beneath it, inside the inspector: the name, the current value at the right.
 * The list belongs to the editor, so every theme draws it with its own rows and it opens without waiting on Steam's
 * menu layer. A picks a choice and closes it, B closes it; either way the focus goes back to the row. Without `value`
 * it is a list of actions.
 */
export function MenuRow<T extends string>({ label, value, options, onPick, leading }: {
  label: string;
  value?: T | null;
  options: MenuOption<T>[];
  onPick: (value: T) => void;
  leading?: ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const back = useRef(false);
  const current = options.find((option) => option.value === value);

  // Opening lands on the chosen value (or the first one); closing returns to the row it came from.
  useLayoutEffect(() => {
    const root = box.current;
    if (!root) return;
    if (open) {
      const items = [...root.querySelectorAll<HTMLElement>("[data-menu-option]")];
      const item = items.find((candidate) => candidate.dataset.menuOption === value) ?? items[0];
      const target = item?.querySelector<HTMLElement>(".DialogButton") ?? item;
      // The row stays in sight above its choices whenever they fit; the chosen one wins when they do not.
      root.scrollIntoView?.({ block: "nearest" });
      focusControl(target);
    } else if (back.current) {
      back.current = false;
      focusControl(root.querySelector<HTMLElement>(".DialogButton") ?? undefined);
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const close = () => { back.current = true; setOpen(false); };
  return (
    <div ref={box} style={{ display: "flex", flexDirection: "column" }}>
      <ListRow label={label} ariaLabel={current ? `${label}: ${current.label}` : label} leading={leading} expanded={open} onPick={() => (open ? close() : setOpen(true))}
        trailing={(
          <span style={{ display: "flex", alignItems: "center", gap: theme.space.sm, color: theme.ev.textMuted, fontSize: theme.ev.fontBody }}>
            {current && <span style={{ maxWidth: 160, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{current.label}</span>}
            {open ? <LuChevronUp aria-hidden /> : <LuChevronDown aria-hidden />}
          </span>
        )} />
      {open && (
        <Focusable onCancelButton={(event: { stopPropagation?: () => void }) => { event?.stopPropagation?.(); close(); }}
          role="listbox" aria-label={label} style={{ paddingLeft: theme.space.lg, paddingTop: theme.space.xs, paddingBottom: theme.space.sm }}>
          <RowList gap={theme.space.xs}>
            {options.map((option) => (
              <div key={option.value} data-menu-option={option.value}>
                <ListRow dense label={option.label} active={option.value === value} leading={option.preview}
                  onPick={() => { close(); if (option.value !== value) onPick(option.value); }} />
              </div>
            ))}
          </RowList>
        </Focusable>
      )}
    </div>
  );
}
