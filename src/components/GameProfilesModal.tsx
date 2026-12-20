import { FC, useEffect, useMemo, useRef, useState } from "react";
import { ModalRoot, Focusable } from "@decky/ui";
import { refocusWhenRemoved } from "../navigation/refocusWhenRemoved";
import { showModal } from "../navigation/showModal";
import { LuTrash2, LuGamepad2 } from "react-icons/lu";

import { useI18n } from "../i18n";
import { theme } from "../theme";
import { Loading } from "./Loading";
import { syncSteamOverlayForGame } from "../mangohud/hudGameSync";
import { GameProfileRow, listGameProfiles, resetGameProfiles } from "../api";
import { configuredSections } from "../system/gameProfiles";
import { sectionLine, SectionLine } from "../system/gameProfileSummary";
import { isNonSteamKey, nonSteamName } from "../tdp/gameIdentity";
import { FocusRoot } from "./FocusRoot";

/** Resolve a stored appid to a display name. Steam games via the app store (missing =
 *  uninstalled); non-Steam shortcuts carry their name in the "ns:" key. */
function resolveName(appid: string): { name: string; installed: boolean } {
  if (isNonSteamKey(appid)) return { name: nonSteamName(appid), installed: true };
  try {
    // appStore is an internal Steam global (not in @decky types) — guarded.
    const ov = (window as unknown as { appStore?: { GetAppOverviewByAppID?: (id: number) => { display_name?: string } | null } })
      .appStore?.GetAppOverviewByAppID?.(Number(appid));
    if (ov?.display_name) return { name: ov.display_name, installed: true };
  } catch {
    /* ignore */
  }
  return { name: appid, installed: false };
}

const GameRow: FC<{ row: GameProfileRow; onReset: (appid: string) => void }> = ({ row, onReset }) => {
  const { t } = useI18n();
  const [confirm, setConfirm] = useState(false);
  const card = useRef<HTMLDivElement>(null);
  const press = () => {
    if (!confirm) {
      setConfirm(true);
      return;
    }
    refocusWhenRemoved(card.current);
    onReset(row.appid);
  };
  // Auto-revert the armed "tap again" state so it doesn't stay stuck (e.g. if the user
  // changes their mind, or a reset RPC failed).
  useEffect(() => {
    if (!confirm) return;
    const id = setTimeout(() => setConfirm(false), 3000);
    return () => clearTimeout(id);
  }, [confirm]);
  const { name, installed } = useMemo(() => resolveName(row.appid), [row.appid]);
  const lines = useMemo(
    () => configuredSections(row).map((s) => sectionLine(s, row, t)).filter((l): l is SectionLine => l !== null),
    [row, t],
  );

  return (
    <div ref={card} style={{ ...theme.card, padding: theme.space.md, marginBottom: theme.space.sm, overflow: "hidden" }}>
      <div style={{ display: "flex", alignItems: "center", gap: theme.space.sm, marginBottom: theme.space.xs }}>
        <LuGamepad2 size={16} color={theme.color.accent} style={{ flexShrink: 0 }} />
        <span style={{ flex: 1, minWidth: 0, fontSize: `var(--pdc-modal-body, ${theme.font.body}px)`, fontWeight: 700, color: theme.color.textPrimary, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {name}
        </span>
        {!installed && (
          <span style={{ fontSize: `var(--pdc-modal-caption, ${theme.font.caption}px)`, color: theme.color.textMuted, fontStyle: "italic", flexShrink: 0 }}>
            {t("gameProfiles.uninstalled")}
          </span>
        )}
      </div>

      {lines.map((l) => (
        <div key={l.label} style={{ fontSize: `var(--pdc-modal-caption, ${theme.font.caption}px)`, color: theme.color.textMuted, lineHeight: 1.5, opacity: l.dim ? 0.5 : 1 }}>
          <span style={{ color: theme.color.textPrimary, fontWeight: 600 }}>{l.label}</span> {l.text}
          {l.dim && <span> · {t("gameProfiles.followsGlobal")}</span>}
        </div>
      ))}

      <Focusable
        style={{
          display: "flex", alignItems: "center", justifyContent: "center", gap: theme.space.xs,
          marginTop: theme.space.sm, padding: "6px 12px", borderRadius: theme.shape.control,
          background: confirm ? theme.color.danger : theme.color.surfaceRaised,
          boxShadow: `inset 0 0 0 1px ${theme.color.hairline}`,
          color: confirm ? "#ffffff" : theme.color.textPrimary, fontSize: `var(--pdc-modal-body, ${theme.font.body}px)`, cursor: "pointer",
        }}
        onActivate={press}
        onClick={press}
      >
        <LuTrash2 size={14} /> {confirm ? t("gameProfiles.resetConfirm") : t("gameProfiles.reset")}
      </Focusable>
    </div>
  );
};

const GameProfilesBody: FC = () => {
  const { t } = useI18n();
  const [rows, setRows] = useState<GameProfileRow[] | null>(null);

  useEffect(() => {
    listGameProfiles().then(setRows).catch(() => setRows([]));
  }, []);

  const onReset = (appid: string) => {
    resetGameProfiles(appid)
      .then((next) => {
        setRows(next);
        void syncSteamOverlayForGame().catch(() => {});
      })
      .catch(() => {});
  };

  return (
    <div style={{ padding: theme.space.md }}>
      <div style={{ fontSize: "var(--pdc-modal-title, 16px)", fontWeight: 700, color: theme.color.textPrimary, marginBottom: theme.space.xs }}>
        {t("gameProfiles.title")}
      </div>
      <div style={{ fontSize: `var(--pdc-modal-caption, ${theme.font.caption}px)`, color: theme.color.textMuted, marginBottom: theme.space.md, lineHeight: 1.4 }}>
        {t("gameProfiles.desc")}
      </div>
      {rows === null ? (
        <Loading />
      ) : rows.length === 0 ? (
        <div style={{ fontSize: `var(--pdc-modal-body, ${theme.font.body}px)`, color: theme.color.textMuted }}>{t("gameProfiles.empty")}</div>
      ) : (
        rows.map((row) => <GameRow key={row.appid} row={row} onReset={onReset} />)
      )}
    </div>
  );
};

const GameProfilesModal: FC<{ closeModal?: () => void }> = ({ closeModal }) => (
  <ModalRoot closeModal={closeModal} bAllowFullSize>
    <FocusRoot settingsModal="profiles">
      <GameProfilesBody />
    </FocusRoot>
  </ModalRoot>
);

/** Open the full-screen per-game profile overview (Ajustes). */
export function openGameProfilesModal(): void {
  showModal(<GameProfilesModal />, window, undefined, "game_profiles");
}
