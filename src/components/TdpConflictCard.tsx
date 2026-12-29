import { FC } from "react";
import { LuTriangleAlert } from "react-icons/lu";

import { useI18n } from "../i18n";
import { NoticeActionButton, NoticeDismissButton } from "./NoticeCard";
import { steamOnlyConflict } from "../tdp/conflict";
import { theme } from "../theme";

interface RivalRowProps {
  name: string;
  desc: string;
  action: string;
  onAction: () => void;
}

const RivalRow: FC<RivalRowProps> = ({ name, desc, action, onAction }) => (
  <div
    style={{
      display: "flex",
      flexDirection: "column",
      alignItems: "stretch",
      gap: theme.space.sm,
      marginTop: theme.space.sm,
      padding: `${theme.space.sm}px ${theme.space.md}px`,
      borderRadius: theme.shape.container,
      background: theme.color.surface,
      boxShadow: `inset 0 0 0 1px ${theme.color.hairline}`,
    }}
  >
    <div style={{ flex: "1 1 auto", minWidth: 0 }}>
      <div style={{ fontSize: theme.font.body, fontWeight: 600, color: theme.color.textPrimary }}>
        {name}
      </div>
      <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{desc}</div>
    </div>
    <NoticeActionButton label={action} onActivate={onAction} />
  </div>
);

interface Props {
  rivals: { plugins: string[]; hhd: boolean; powerstation: boolean; steamOsManager?: boolean };
  onDisableRival: (name: string) => void;
  onTakeHhd: () => void;
  onDisablePdcTdp: () => void;
  onHide?: () => void;
}

export const TdpConflictCard: FC<Props> = ({
  rivals,
  onDisableRival,
  onTakeHhd,
  onDisablePdcTdp,
  onHide,
}) => {
  const { t } = useI18n();
  const steam = steamOnlyConflict(rivals);
  return (
    <div
      style={{
        ...theme.card,
        padding: theme.space.md,
        marginTop: theme.space.section,
        marginBottom: theme.space.sm,
        overflow: "hidden",
        boxShadow: `inset 0 0 0 1px ${theme.color.warn}55`,
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: theme.space.xs,
          fontSize: theme.font.body,
          fontWeight: 700,
          color: theme.color.warn,
        }}
      >
        <LuTriangleAlert size={16} color={theme.color.warn} /> {t(steam ? "tdp.conflict.take.title" : "tdp.conflict.card.title")}
      </div>
      <div
        style={{
          fontSize: theme.font.caption,
          color: theme.color.textMuted,
          marginTop: theme.space.xs,
          lineHeight: 1.4,
        }}
      >
        {t(
          steam
            ? "tdp.conflict.steamos.desc"
            : rivals.powerstation
            ? "tdp.conflict.card.desc.powerstation"
            : "tdp.conflict.card.desc",
        )}
      </div>
      {rivals.plugins.map((name) => (
        <RivalRow
          key={name}
          name={name}
          desc={t("tdp.conflict.plugin.desc")}
          action={t("tdp.conflict.disable", { name })}
          onAction={() => onDisableRival(name)}
        />
      ))}
      {rivals.hhd && (
        <RivalRow
          name={t("tdp.conflict.hhd")}
          desc={t("tdp.conflict.hhd.desc")}
          action={t("tdp.control.panel")}
          onAction={onTakeHhd}
        />
      )}
      {steam && (
        <RivalRow
          name="SteamOS Manager"
          desc={t("tdp.conflict.steamos.detected")}
          action={t("tdp.conflict.steamos.release")}
          onAction={onDisablePdcTdp}
        />
      )}
      {rivals.powerstation && (
        <RivalRow
          name={t("tdp.conflict.powerstation")}
          desc={t("tdp.conflict.powerstation.desc")}
          action={t("tdp.conflict.powerstation.disablePdc")}
          onAction={onDisablePdcTdp}
        />
      )}
      {(rivals.plugins.length > 0 || rivals.hhd) && !rivals.powerstation && !steam && (
        <NoticeDismissButton label={t("tdp.conflict.leave")} onActivate={onDisablePdcTdp} />
      )}
      {onHide && <NoticeDismissButton label={t("tdp.control.panel")} onActivate={onHide} />}
    </div>
  );
};
