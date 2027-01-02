import { ButtonItem } from "@decky/ui";
import type { CSSProperties } from "react";

import { useI18n } from "../i18n";
import { theme } from "../theme";
import type { ThemeCardModel } from "../themes/state";

interface Props {
  channel: NonNullable<ThemeCardModel["channel"]>;
  installedVersion: string | undefined;
  targetVersion: string | undefined;
  surfaceStyle: CSSProperties;
  disabled: boolean;
  onLink: () => void;
  onInstall: (version: string) => void;
}

/** Why an early build is off and how to have it back, or the one this person can still install. */
export function ThemeHoldNotice({ channel, installedVersion, targetVersion, surfaceStyle, disabled, onLink, onInstall }: Props) {
  const { t } = useI18n();
  const { hold } = channel;
  const own = channel.kept && channel.kept !== installedVersion && (hold || (!installedVersion && channel.kept !== targetVersion)) ? channel.kept : null;
  if (!hold && !own) return null;
  return (
    <div data-pdc-theme-hold={hold?.reason ?? "kept"} data-pdc-theme-status-surface="true" style={surfaceStyle}>
      {hold ? <div role="status" style={{ fontWeight: 750 }}>{t("themes.hold.title")}</div> : null}
      <div data-pdc-theme-muted style={{ marginTop: hold ? theme.space.xs : 0, lineHeight: 1.45 }}>
        {hold ? t(hold.reason === "no_access" ? "themes.hold.noAccess" : "themes.hold.link") : t("themes.hold.kept")}
      </div>
      <div data-pdc-theme-action="true" style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, marginTop: theme.space.md }}>
        {own ? (
          <ButtonItem layout="below" disabled={disabled} onClick={() => onInstall(own)}>{t("themes.hold.install", { version: `v${own}` })}</ButtonItem>
        ) : null}
        {hold ? (
          <ButtonItem layout="below" disabled={disabled} onClick={onLink}>{t(hold.reason === "no_access" ? "themes.connect.retry" : "themes.connect.title")}</ButtonItem>
        ) : null}
      </div>
    </div>
  );
}
