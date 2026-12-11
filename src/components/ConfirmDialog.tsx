import { FC, ReactNode } from "react";
import { DialogBody, DialogBodyText, DialogButton, DialogFooter, DialogHeader, Focusable, ModalRoot } from "@decky/ui";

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

/** Compact confirm/cancel alert. Shown via showModal; confirm runs onConfirm then closes. Built from Steam's own dialog
 *  parts, so each theme dresses it as it dresses Steam's confirmations. */
export const ConfirmDialog: FC<Props> = ({ title, desc, confirmLabel, cancelLabel, onConfirm, icon, destructive = false, closeModal }) => {
  const confirm = (
    <DialogButton key="confirm" className={destructive ? "Secondary" : "Primary"} style={destructive ? { color: theme.color.danger } : undefined} onClick={() => { closeModal?.(); onConfirm(); }}>
      {confirmLabel}
    </DialogButton>
  );
  const cancel = <DialogButton key="cancel" className="Secondary" onClick={() => closeModal?.()}>{cancelLabel}</DialogButton>;
  return (
    <ModalRoot onCancel={closeModal} onEscKeypress={closeModal}>
      <FocusRoot native>
        <DialogHeader>{icon ? <span style={{ display: "inline-flex", alignItems: "center", gap: theme.space.xs }}>{icon}{title}</span> : title}</DialogHeader>
        <DialogBody>
          <DialogBodyText>{desc}</DialogBodyText>
          <DialogFooter>
            <Focusable className="DialogTwoColLayout _DialogColLayout" flow-children="row">
              {destructive ? [cancel, confirm] : [confirm, cancel]}
            </Focusable>
          </DialogFooter>
        </DialogBody>
      </FocusRoot>
    </ModalRoot>
  );
};
