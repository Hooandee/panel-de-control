import { type FC, useRef, useSyncExternalStore } from "react";
import { Focusable } from "@decky/ui";
import { LuDownload } from "react-icons/lu";

import type { UpdateInfo } from "../api";
import { QamAction } from "../components/QamAction";
import type { Lang } from "../i18n";
import { refocusWhenRemoved } from "../navigation/refocusWhenRemoved";
import { showModal } from "../navigation/showModal";
import { onPrefsHealed, readString, writeString } from "../system/pdcStorage";
import { theme } from "../theme";
import { getUpdaterStrings } from "./strings";
import { UpdateModal } from "./UpdateModal";
import type { UpdateStatus } from "./useUpdate";

interface Props {
  lang: Lang;
  info: UpdateInfo | null;
  status: UpdateStatus;
}

export const UPDATE_DISMISSED_KEY = "pdc:updateDismissedVersion";

const listeners = new Set<() => void>();
const getDismissedVersion = () => readString(UPDATE_DISMISSED_KEY);

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  const unhealed = onPrefsHealed(listener);
  return () => {
    listeners.delete(listener);
    unhealed();
  };
}

function dismiss(version: string): void {
  writeString(UPDATE_DISMISSED_KEY, version);
  listeners.forEach((listener) => listener());
}

const buttonStyle = {
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  gap: 6,
  boxSizing: "border-box",
  minHeight: 38,
  padding: "8px 12px",
  borderRadius: theme.radius.sm,
  fontSize: theme.font.caption,
  fontWeight: 700,
  whiteSpace: "nowrap",
  cursor: "pointer",
} as const;

const VisibleUpdateNotice: FC<{ lang: Lang; info: UpdateInfo }> = ({ lang, info }) => {
  const t = getUpdaterStrings(lang).floating;
  const cardRef = useRef<HTMLDivElement>(null);
  const locked = useRef(false);
  const run = async (action: () => void) => {
    if (locked.current) return;
    locked.current = true;
    try {
      await action();
    } finally {
      locked.current = false;
    }
  };
  const update = () => { showModal(<UpdateModal lang={lang} latest={info.latest} notes={info.notes} />); };
  const later = () => {
    refocusWhenRemoved(cardRef.current);
    dismiss(info.latest);
  };

  return (
    <div
      ref={cardRef}
      data-update-notice="card"
      role="status"
      aria-live="polite"
      style={{
        ...theme.card,
        padding: theme.space.md,
        boxShadow: `inset 0 0 0 1px ${theme.color.accent}`,
      }}
    >
      <div style={{ fontSize: theme.font.body, fontWeight: 700, color: theme.color.textPrimary }}>{t.title}</div>
      <div style={{ marginTop: 2, fontSize: theme.font.caption, color: theme.color.textMuted }}>
        {`v${info.current} → v${info.latest}`}
      </div>
      <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.sm, marginTop: theme.space.sm }}>
        <QamAction
          label={t.update}
          part="update-notice-install"
          onPress={() => run(update)}
          style={{ ...buttonStyle, flex: 1, minWidth: 0, background: theme.color.accent, color: theme.color.onAccent }}
        >
          <LuDownload size={16} />
          {t.update}
        </QamAction>
        <QamAction
          label={t.later}
          part="update-notice-later"
          onPress={() => run(later)}
          style={{
            ...buttonStyle,
            flex: "0 0 auto",
            background: theme.color.surface,
            color: theme.color.textPrimary,
            boxShadow: `inset 0 0 0 1px ${theme.color.hairline}`,
          }}
        >
          {t.later}
        </QamAction>
      </Focusable>
    </div>
  );
};

export const UpdateNotice: FC<Props> = ({ lang, info, status }) => {
  const dismissed = useSyncExternalStore(subscribe, getDismissedVersion, getDismissedVersion);
  if (info?.has_update !== true || info.latest === dismissed || status === "installing" || status === "done") return null;
  return <VisibleUpdateNotice lang={lang} info={info} />;
};
