import { DialogButton, Focusable } from "@decky/ui";
import type { CSSProperties } from "react";
import { LuCheck } from "react-icons/lu";

import { useI18n } from "../i18n";
import { theme } from "../theme";
import type { ChannelName } from "../themes/themeChannels";
import type { ThemeCardModel } from "../themes/state";
import { SegmentedTabs } from "./SegmentedTabs";

interface Props {
  channel: NonNullable<ThemeCardModel["channel"]>;
  surfaceStyle: CSSProperties;
  disabled: boolean;
  /** Why the last press did nothing, already translated. */
  problem: string | null;
  onPick: (channel: ChannelName) => void;
  onUnlink: () => void;
}

export function ThemeChannelSection({ channel, surfaceStyle, disabled, problem, onPick, onUnlink }: Props) {
  const { t } = useI18n();
  const { stable, early } = channel.versions;
  if (!early) return null;
  return (
    <section data-pdc-theme-channel={channel.channel} data-pdc-theme-status-surface="true" style={surfaceStyle}>
      <div data-pdc-theme-muted style={{ ...theme.sectionLabel, marginBottom: theme.space.sm }}>{t("themes.channel.title")}</div>
      {stable ? (
        <SegmentedTabs<ChannelName>
          label={t("themes.channel.title")}
          large
          value={channel.channel}
          tabs={[
            { value: "stable", label: t("themes.channel.stable"), detail: `v${stable}` },
            { value: "early", label: t("themes.channel.early"), detail: `v${early}` },
          ]}
          onChange={(next) => { if (!disabled && next !== channel.channel) onPick(next); }}
        />
      ) : null}
      {channel.action === "needs_panel" ? (
        <div data-pdc-theme-warning style={{ marginTop: theme.space.sm }}>{t("themes.remote.incompatible-panel")}</div>
      ) : null}
      {problem ? <div role="alert" data-pdc-theme-warning style={{ marginTop: theme.space.sm }}>{problem}</div> : null}
      <Focusable style={{ display: "flex", alignItems: "center", gap: theme.space.md, marginTop: theme.space.sm, minHeight: 40 }}>
        <span data-pdc-theme-muted style={{ flex: 1, minWidth: 0, lineHeight: 1.45 }}>
          {channel.linked ? <><LuCheck size={14} aria-hidden color={theme.color.ok} /> {t("themes.channel.linked")}</> : t("themes.channel.desc")}
        </span>
        {channel.linked ? (
          <DialogButton style={{ width: "auto", minWidth: 0, flexShrink: 0 }} disabled={disabled} onClick={onUnlink}>{t("themes.channel.unlink")}</DialogButton>
        ) : null}
      </Focusable>
    </section>
  );
}
