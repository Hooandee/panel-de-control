import { FC, ReactNode } from "react";
import { DialogButton, ModalRoot, Focusable } from "@decky/ui";

import { theme } from "../theme";
import { FocusRoot } from "./FocusRoot";

interface Props {
  title: string;
  desc: string;
  confirmLabel: string;
  cancelLabel: string;
  onConfirm: () => void;
  icon?: ReactNode; // optional leading icon in the title row
  /** Cancel comes first, so it holds the focus when the dialog opens, and the confirm button is colored as dangerous. */
  destructive?: boolean;
  closeModal?: () => void;
}

/** Compact confirm/cancel alert. Shown via showModal; confirm runs onConfirm then closes. */
export const ConfirmDialog: FC<Props> = ({ title, desc, confirmLabel, cancelLabel, onConfirm, icon, destructive = false, closeModal }) => {
  const confirm = (
    <DialogButton key="confirm" style={{ flex: 1, minWidth: 0, ...(destructive ? { color: theme.color.danger } : {}) }} onClick={() => { closeModal?.(); onConfirm(); }}>
      {confirmLabel}
    </DialogButton>
  );
  const cancel = (
    <DialogButton key="cancel" style={{ flex: 1, minWidth: 0 }} onClick={() => closeModal?.()}>
      {cancelLabel}
    </DialogButton>
  );
  return (
  <ModalRoot onCancel={closeModal} onEscKeypress={closeModal}>
    <FocusRoot style={{ display: "flex", flexDirection: "column", gap: theme.space.md }}>
      <div style={{ display: "flex", alignItems: "center", gap: theme.space.xs, fontSize: 20, fontWeight: 700 }}>
        {icon}
        {title}
      </div>
      <div style={{ fontSize: theme.font.body, color: theme.color.textPrimary, lineHeight: 1.4 }}>{desc}</div>
      <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.sm }}>
        {destructive ? [cancel, confirm] : [confirm, cancel]}
      </Focusable>
    </FocusRoot>
  </ModalRoot>
);
};
