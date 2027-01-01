import { FC } from "react";
import { ToggleField, Focusable } from "@decky/ui";
import { LuBatteryFull, LuBatteryLow, LuHeartPulse, LuPlug, LuRefreshCw, LuZap } from "react-icons/lu";

import { BatteryState } from "../api";
import { useI18n } from "../i18n";
import { theme } from "../theme";
import { batteryColor, batteryStatusKey, clampThreshold, formatCapacity, formatEta } from "../system/battery";
import { BatteryGlyph } from "./BatteryGlyph";
import { ContainedSlider } from "./ContainedSlider";
import { NoticeRow } from "./NoticeRow";

interface Props {
  state: BatteryState;
  onSetLimit: (enabled: boolean, percent: number | null) => void;
  onSetFullChargeOnce: (enabled: boolean) => void;
  hideHealth?: boolean;
  hideLimitControl?: boolean;
}

const Chip: FC<{ icon: React.ReactNode; label: string; value: string; grow?: number }> = ({ icon, label, value, grow = 1 }) => (
  <div style={{ ...theme.tile, flex: `${grow} 1 0`, display: "flex", flexDirection: "column", gap: 2 }}>
    <span style={{ display: "inline-flex", alignItems: "center", gap: theme.space.xs, fontSize: theme.font.caption, color: theme.color.textMuted }}>
      {icon} {label}
    </span>
    <span style={{ fontSize: theme.font.body, fontWeight: 700, color: theme.color.textPrimary, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" }}>
      {value}
    </span>
  </div>
);

export const BatteryCard: FC<Props> = ({
  state,
  onSetLimit,
  onSetFullChargeOnce,
  hideHealth = false,
  hideLimitControl = false,
}) => {
  const { t } = useI18n();
  const { battery: b, charge_limit: cl } = state;
  const managed = cl.managed && cl.supported;
  const fullOnceKey = cl.full_charge_once.status === "failed"
    ? "failed"
    : cl.full_charge_once.active ? "active" : "ready";

  if (!b.present) {
    return (
      <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>
        {t("system.battery.absent")}
      </div>
    );
  }

  const percent = b.percent ?? 0;
  const charging = b.status === "Charging";
  const statusKey = batteryStatusKey(b.status, b.ac_online);

  let statusText: string;
  let statusIcon: React.ReactNode;
  if (statusKey === "charging") {
    statusText = t("system.battery.charging");
    statusIcon = <LuZap size={13} color={theme.color.accent} />;
  } else if (statusKey === "connected") {
    statusText = t("system.battery.connected");
    statusIcon = <LuPlug size={13} color={theme.color.textMuted} />;
  } else {
    const eta = formatEta(b.eta_seconds);
    statusText = eta === "—" ? t("system.battery.discharging") : `${t("system.battery.discharging")} · ${eta}`;
    const Icon = percent <= 15 ? LuBatteryLow : LuBatteryFull;
    statusIcon = <Icon size={13} color={theme.color.textMuted} />;
  }

  return (
      <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, overflow: "hidden" }}>
        <div style={{ display: "flex", alignItems: "center", gap: theme.space.md }}>
          <BatteryGlyph percent={percent} color={batteryColor(percent, charging)} limit={managed && cl.enabled && cl.adjustable ? cl.percent : null} />
          <span style={{ fontSize: theme.font.value, fontWeight: 700, lineHeight: 1, color: theme.color.textPrimary, fontVariantNumeric: "tabular-nums" }}>
            {b.percent === null ? "—" : `${percent}%`}
          </span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: theme.space.xs, fontSize: theme.font.caption, color: theme.color.textMuted, whiteSpace: "nowrap" }}>
          {statusIcon} {statusText}
        </div>

        {!hideHealth && b.health_percent !== null && (
          <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: theme.font.caption, color: theme.color.textMuted }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: theme.space.xs }}>
                <LuHeartPulse size={12} /> {t("system.battery.health")}
              </span>
              <span style={{ color: theme.color.textPrimary, fontWeight: 700, fontVariantNumeric: "tabular-nums" }}>{b.health_percent}%</span>
            </div>
            <div style={{ height: 4, borderRadius: 2, background: theme.color.hairline, overflow: "hidden" }}>
              <div style={{ height: "100%", width: `${b.health_percent}%`, background: theme.color.ok }} />
            </div>
          </div>
        )}

        {!hideHealth && (b.cycle_count !== null || b.energy_full_mwh !== null) && (
          <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.sm }}>
            {b.cycle_count !== null && (
              <Chip icon={<LuRefreshCw size={11} />} label={t("system.battery.cycles")} value={String(b.cycle_count)} grow={1} />
            )}
            {b.energy_full_mwh !== null && (
              <Chip
                icon={<LuBatteryFull size={11} />}
                label={t("system.battery.capacity")}
                grow={2}
                value={formatCapacity(b.energy_full_mwh, b.energy_full_design_mwh)}
              />
            )}
          </Focusable>
        )}

        {cl.limit_unconfirmed && cl.enabled && !hideLimitControl && (
          <NoticeRow tone="warn" action={{
            label: t("system.battery.limit.forget"),
            onPress: () => onSetLimit(false, cl.percent),
          }}>
            {t("system.battery.limit.unconfirmed", { percent: cl.percent ?? "" })}
          </NoticeRow>
        )}
        {managed && !hideLimitControl && (
          <div style={{ borderTop: `1px solid ${theme.color.hairline}`, paddingTop: theme.space.xs }}>
            <ToggleField
              label={t("system.battery.limit")}
              description={t("system.battery.limit.desc")}
              checked={cl.enabled}
              onChange={(v) => onSetLimit(v, cl.percent)}
              bottomSeparator="none"
            />
            {cl.enabled && cl.adjustable && cl.percent !== null && (
              <div style={{ display: "flex", alignItems: "center", gap: theme.space.sm }}>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <ContainedSlider
                    value={cl.percent}
                    min={cl.min}
                    max={cl.max}
                    step={5}
                    showValue={false}
                    disabled={cl.full_charge_once.active}
                    onChange={(v) => onSetLimit(true, clampThreshold(v, cl.min, cl.max))}
                  />
                </div>
                <span style={{ fontSize: theme.font.body, fontWeight: 700, color: theme.color.textPrimary, fontVariantNumeric: "tabular-nums", minWidth: 40, textAlign: "right" }}>
                  {cl.percent}%
                </span>
              </div>
            )}
            {cl.enabled && !cl.adjustable && cl.applied_percent !== null && (
              <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>
                {t("system.battery.limit.fixed", { percent: cl.applied_percent })}
              </div>
            )}
            {cl.enabled && !cl.adjustable && cl.percent === null && (
              <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>
                {t("system.battery.limit.fixed.unknown")}
              </div>
            )}
            {cl.full_charge_once.available && (
              <ToggleField
                label={t("system.battery.fullOnce.title")}
                description={cl.percent === null
                  ? t(`system.battery.fullOnce.${fullOnceKey}.unknown`)
                  : t(`system.battery.fullOnce.${fullOnceKey}`, { percent: cl.percent })}
                checked={cl.full_charge_once.active}
                onChange={onSetFullChargeOnce}
                bottomSeparator="none"
              />
            )}
          </div>
        )}
      </div>
  );
};
