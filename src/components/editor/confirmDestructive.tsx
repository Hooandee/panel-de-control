import { DialogBody, DialogBodyText, DialogButtonPrimary, DialogButtonSecondary, DialogFooter, DialogHeader, Focusable, ModalRoot } from "@decky/ui";
import { FC } from "react";

import { showModal } from "../../navigation/showModal";
import { theme } from "../../theme";
import { FocusRoot } from "../FocusRoot";
import { Sheet, SheetActions, SheetButton } from "./Sheet";

export interface DestructiveCopy {
  title: string;
  desc: string;
  confirmLabel: string;
  cancelLabel: string;
}

interface Props extends DestructiveCopy {
  onConfirm: () => void;
  closeModal?: () => void;
}

/**
 * Destructive confirmation that opens with the safe choice focused. It is built from Steam's own dialog parts
 * (header, body text, footer buttons), so a theme paints it as every other confirmation of the console.
 */
const SafeConfirm: FC<Props> = ({ title, desc, confirmLabel, cancelLabel, onConfirm, closeModal }) => (
  <ModalRoot onCancel={closeModal} onEscKeypress={closeModal} bDestructiveWarning>
    <FocusRoot style={{ display: "flex", flexDirection: "column" }}>
      <DialogHeader>{title}</DialogHeader>
      <DialogBody>
        <DialogBodyText>{desc}</DialogBodyText>
      </DialogBody>
      <DialogFooter>
        <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.sm }}>
          <DialogButtonSecondary style={{ flex: 1, minWidth: 0 }} onClick={() => closeModal?.()}>{cancelLabel}</DialogButtonSecondary>
          <DialogButtonPrimary style={{ flex: 1, minWidth: 0 }} onClick={() => { closeModal?.(); onConfirm(); }}>{confirmLabel}</DialogButtonPrimary>
        </Focusable>
      </DialogFooter>
    </FocusRoot>
  </ModalRoot>
);

/** The same confirmation as a sheet inside a full-screen editor: centered, safe choice focused, B cancels. */
export const DestructiveSheet: FC<DestructiveCopy & { onConfirm: () => void; onCancel: () => void }> = ({ title, desc, confirmLabel, cancelLabel, onConfirm, onCancel }) => {
  return (
    <Sheet title={title} onClose={onCancel} width={420} footer={(
      <SheetActions>
        <SheetButton label={cancelLabel} onPress={onCancel} />
        <SheetButton label={confirmLabel} onPress={onConfirm} tone="danger" />
      </SheetActions>
    )}>
      <div>{desc}</div>
    </Sheet>
  );
};

/** `parent` is the window the caller lives in: a confirmation asked from an editor must open
 *  over that editor in Steam's main window, not in the quick access menu it closed. */
export function confirmDestructive(props: Omit<Props, "closeModal">, parent: Window = window, onDismiss?: () => void): { Close: () => void } {
  return showModal(<SafeConfirm {...props} />, parent, { fnOnClose: onDismiss });
}
