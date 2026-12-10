import { CSSProperties, FC, ReactNode, useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { ensureFocusStyles, PDC_ROOT } from "../focus";
import { currentAccentRgb } from "../system/accentColor";
import { useAccent } from "../system/useAccent";
import { setQamDocument } from "../qamDocument";
import { watchThemeAccent } from "../system/themeAccent";
import { getThemeTokensVersion, subscribeThemeTokens } from "../system/themeTokens";

interface Props {
  children: ReactNode;
  settingsModal?: string;
  style?: CSSProperties;
  // The main panel root publishes its document so the plugin-list localizer can
  // reach the surrounding QAM. Modals are separate documents — they must not set it.
  publishDocument?: boolean;
  // Leaves the focus to Steam and the active theme: no Panel ring on gpfocus.
  native?: boolean;
}

// Scopes the focus ring to its subtree and injects the sheet into that subtree's own
// document — the panel and each showModal modal are separate documents, and the
// plugin's `document` global is neither.
export const FocusRoot: FC<Props> = ({ children, style, publishDocument, settingsModal, native }) => {
  useAccent(); // recolour when the accent changes
  const tokens = useSyncExternalStore(subscribeThemeTokens, getThemeTokensVersion, getThemeTokensVersion);
  const [panelDocument, setPanelDocument] = useState<Document | null>(null);
  const ref = useCallback(
    (el: HTMLDivElement | null) => {
      if (!el) return;
      ensureFocusStyles(el.ownerDocument);
      if (publishDocument) {
        setQamDocument(el.ownerDocument);
        setPanelDocument(el.ownerDocument);
      }
    },
    [publishDocument],
  );
  useEffect(() => (panelDocument ? watchThemeAccent(panelDocument) : undefined), [panelDocument]);
  useEffect(() => {
    if (panelDocument) ensureFocusStyles(panelDocument);
  }, [panelDocument, tokens]);
  const vars = { [`--pdc-accent-rgb`]: currentAccentRgb() } as CSSProperties;
  return (
    <div className={native ? undefined : PDC_ROOT} data-pdc-settings-modal={settingsModal} ref={ref} style={{ ...vars, ...style }}>
      {children}
    </div>
  );
};
