import { CSSProperties, FC, ReactNode, useEffect, useRef, useState } from "react";
import { Focusable, PanelSectionRow } from "@decky/ui";
import { LuGauge, LuRefreshCw, LuScale, LuTriangleAlert, LuVolumeX, LuZap } from "react-icons/lu";

import { DesktopPowerMode } from "../api";
import { clockText, metricText, vramView } from "../desktop/presentation";
import { useDesktopState } from "../desktop/useDesktop";
import { useI18n } from "../i18n";
import { theme } from "../theme";
import { DesktopPowerDial } from "./DesktopPowerDial";
import { DesktopPowerSlider } from "./DesktopPowerSlider";
import { segmentItemStyle } from "./segmented";

const MODES: DesktopPowerMode[] = ["free", "silent", "balanced", "performance"];
const ICONS: Record<Exclude<DesktopPowerMode, "custom">, ReactNode> = {
  free: <LuRefreshCw size={13} />,
  silent: <LuVolumeX size={13} />,
  balanced: <LuScale size={13} />,
  performance: <LuZap size={13} />,
};

const UNTOUCHED: { cpu: number | null; gpu: number | null } = { cpu: null, gpu: null };

const GPU_REASONS: Record<string, string> = {
  shared: "desktop.gpu.reason.shared",
  asleep: "desktop.gpu.reason.asleep",
  driver_refuses: "desktop.gpu.reason.driver",
};

const noteStyle: CSSProperties = { padding: "0 4px", fontSize: 10, lineHeight: 1.35, color: theme.color.textMuted };

const metricGrid: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
  gap: theme.space.sm,
};

const Metric: FC<{ label: string; value: string; wide?: boolean; progress?: number; testId?: string }> = ({ label, value, wide, progress, testId }) => (
  <div
    data-testid={testId}
    style={{
      ...theme.tile,
      gridColumn: wide ? "1 / -1" : undefined,
      boxSizing: "border-box",
      display: "flex",
      flexDirection: "column",
      justifyContent: progress == null ? "flex-start" : "space-between",
      gap: progress == null ? 2 : theme.space.xs,
      minHeight: wide ? 58 : 66,
    }}
  >
    <span style={{ fontSize: 9, fontWeight: 600, letterSpacing: "0.08em", textTransform: "uppercase", color: theme.color.textMuted, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{label}</span>
    <span style={{ fontSize: value.length > 14 ? 13 : 20, fontWeight: 680, lineHeight: 1.05, letterSpacing: value.length > 14 ? 0 : "-0.035em", color: theme.color.textPrimary, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{value}</span>
    {progress != null && (
      <div style={{ height: 4, overflow: "hidden", borderRadius: 4, background: theme.color.hairline }}>
        <div style={{ width: `${progress * 100}%`, height: "100%", borderRadius: 4, background: "#43d8ff" }} />
      </div>
    )}
  </div>
);

export const DesktopPowerRecoveryCard: FC<{
  kind: "migration" | "unavailable";
  onRetry: () => void;
}> = ({ kind, onRetry }) => {
  const { t } = useI18n();
  return (
    <PanelSectionRow>
      <div style={{ ...theme.card, padding: theme.space.md, display: "flex", flexDirection: "column", gap: theme.space.sm }}>
        <div style={{ display: "flex", alignItems: "center", gap: theme.space.sm }}>
          <LuTriangleAlert size={18} color={theme.color.warn} />
          <span style={{ fontSize: theme.font.body, fontWeight: 650, color: theme.color.textPrimary }}>
            {t(`desktop.${kind}.title`)}
          </span>
        </div>
        <span style={{ fontSize: theme.font.caption, lineHeight: 1.4, color: theme.color.textMuted }}>
          {t(`desktop.${kind}.desc`)}
        </span>
        <Focusable
          onActivate={onRetry}
          onClick={onRetry}
          style={{ ...segmentItemStyle(false), minHeight: 36, color: theme.color.textPrimary }}
        >
          <LuRefreshCw size={14} /> {t("desktop.recovery.retry")}
        </Focusable>
      </div>
    </PanelSectionRow>
  );
};

export const DesktopPowerCard: FC = () => {
  const { t } = useI18n();
  const control = useDesktopState(true);
  const state = control.state;
  const power = state?.power;
  // What is being chosen, until the computer answers; otherwise its own values are shown.
  const [draft, setDraft] = useState<{ cpu: number | null; gpu: number | null }>(UNTOUCHED);
  const [failed, setFailed] = useState(false);
  const commit = useRef<number | null>(null);
  const moved = useRef(UNTOUCHED);
  const cpu = draft.cpu ?? power?.cpu_w ?? power?.cpu_max_w ?? 0;
  const gpu = draft.gpu ?? power?.gpu_w ?? power?.gpu_max_w ?? 0;

  useEffect(() => () => { if (commit.current != null) window.clearTimeout(commit.current); }, []);

  if (control.error) return <DesktopPowerRecoveryCard kind="unavailable" onRetry={control.refresh} />;
  if (state?.migration_pending) {
    return <DesktopPowerRecoveryCard kind="migration" onRetry={control.retryMigration} />;
  }
  if (!state?.enabled) return null;

  // Only what was moved is sent: the other component stays as the system has it.
  const queue = (component: "cpu" | "gpu", value: number) => {
    moved.current = { ...moved.current, [component]: value };
    setDraft((now) => ({ ...now, [component]: value }));
    setFailed(false);
    if (commit.current != null) window.clearTimeout(commit.current);
    commit.current = window.setTimeout(() => {
      const sent = moved.current;
      moved.current = UNTOUCHED;
      void control.applyLimits(sent.cpu, sent.gpu).then((ok) => {
        setFailed(!ok);
        setDraft((now) => ({
          cpu: now.cpu === sent.cpu ? null : now.cpu,
          gpu: now.gpu === sent.gpu ? null : now.gpu,
        }));
      });
    }, 250);
  };
  const cpuFree = Boolean(power?.cpu_averaged) && power?.cpu_w == null && draft.cpu == null;
  const cpuInHero = !power?.gpu_supported && Boolean(power?.cpu_supported);
  const cpuNote = !power?.cpu_supported ? t("desktop.cpu.reason")
    : power.cpu_status === "floor" ? t("desktop.cpu.floor")
    : power.cpu_status === "measurement_lost" ? t("desktop.cpu.lost")
    : power.cpu_averaged && power.cpu_w != null ? t("desktop.cpu.averaged") : null;
  const gpuNote = power?.gpu_supported ? null
    : t(GPU_REASONS[power?.gpu_reason ?? ""] ?? "desktop.gpu.reason.unavailable");
  const telemetry = state.telemetry;
  const gpuRange = power?.gpu_min_w != null && power.gpu_max_w != null;
  const unavailable = t("desktop.metric.unavailable");
  const vram = vramView(telemetry?.vram_used_mb ?? null, telemetry?.vram_total_mb ?? null, unavailable);
  const policy = power?.cpu_policy_supported && power.cpu_policy
    ? t(`desktop.cpu.policy.${power.cpu_policy}`)
    : null;

  return (
    <PanelSectionRow>
      <div style={{ ...theme.card, padding: theme.space.md, display: "flex", flexDirection: "column", gap: theme.space.sm, overflow: "hidden" }}>
        <div style={{ display: "flex", alignItems: "center", gap: theme.space.sm }}>
          <LuGauge size={18} color={theme.color.accent} />
          <span style={{ fontSize: theme.font.body, fontWeight: 650, color: theme.color.textPrimary }}>{t("desktop.power.title")}</span>
        </div>

        <Focusable flow-children="grid" style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 6 }}>
          {MODES.map((mode) => {
            const active = power?.mode === mode;
            const label = t(`desktop.mode.${mode}`);
            return (
              <Focusable key={mode}
                style={{ ...segmentItemStyle(active), boxSizing: "border-box", minWidth: 0, minHeight: "0px", height: 32, padding: "4px 5px", color: active ? theme.color.onAccent : theme.color.textMuted, boxShadow: `inset 0 0 0 1px ${active ? "transparent" : theme.color.hairline}` }}
                title={label} aria-label={label}
                onActivate={() => control.applyMode(mode)} onClick={() => control.applyMode(mode)}>
                {ICONS[mode as Exclude<DesktopPowerMode, "custom">]}
                <span style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{label}</span>
              </Focusable>
            );
          })}
        </Focusable>

        <div data-testid="desktop-power-hero" style={{ display: "grid", gridTemplateColumns: "124px minmax(0, 1fr)", alignItems: "center", gap: theme.space.md, padding: theme.space.sm, borderRadius: theme.shape.container, background: `radial-gradient(100% 100% at 0% 50%, rgba(${theme.color.accentRgb},0.08), transparent 62%), rgba(255,255,255,0.025)`, boxShadow: `inset 0 0 0 1px ${theme.color.hairline}` }}>
          {cpuInHero
            ? <DesktopPowerDial value={cpuFree ? null : cpu} min={power!.cpu_min_w} max={power!.cpu_max_w}
                label={t("desktop.cpu.hero")} unavailable={t("desktop.cpu.unlimited")} />
            : <DesktopPowerDial value={power?.gpu_supported ? gpu : (power?.gpu_w ?? null)} min={power?.gpu_min_w ?? null} max={power?.gpu_max_w ?? null}
                label={t("desktop.gpu.limit")} unavailable={unavailable} />}
          <div style={{ minWidth: 0, display: "flex", flexDirection: "column", alignItems: "flex-start", gap: theme.space.xs }}>
            <span style={{ fontSize: 17, fontWeight: 650, lineHeight: 1.15, color: theme.color.textPrimary }}>{t(cpuInHero ? "desktop.cpu.hero" : "desktop.power.available")}</span>
            {cpuInHero && <span style={noteStyle}>{t("desktop.power.range", { min: power!.cpu_min_w, max: power!.cpu_max_w })}</span>}
            {!cpuInHero && gpuRange && <span style={{ fontSize: 10, lineHeight: 1.35, color: theme.color.textMuted }}>{t("desktop.power.range", { min: power!.gpu_min_w!, max: power!.gpu_max_w! })}</span>}
          </div>
        </div>

        {power?.gpu_supported && gpuRange && (
          <DesktopPowerSlider
            label={t("desktop.gpu.limit")}
            value={gpu}
            min={power.gpu_min_w!}
            max={power.gpu_max_w!}
            onChange={(value) => { queue("gpu", value); }}
          />
        )}
        {power?.cpu_supported && (
          <DesktopPowerSlider
            label={t("desktop.cpu.limit")}
            value={cpu}
            min={power.cpu_min_w}
            max={power.cpu_max_w}
            valueText={cpuFree ? t("desktop.cpu.unlimited") : undefined}
            onChange={(value) => { queue("cpu", value); }}
          />
        )}
        {failed && <span role="status" data-testid="desktop-power-failed" style={{ ...noteStyle, color: theme.color.warn }}>{t("desktop.power.failed")}</span>}
        {gpuNote && <span data-testid="desktop-gpu-note" style={noteStyle}>{gpuNote}</span>}
        {cpuNote && <span data-testid="desktop-cpu-note" style={noteStyle}>{cpuNote}</span>}
        {policy && (
          <span data-testid="desktop-cpu-policy" style={{ minWidth: 0, padding: "0 4px", color: theme.color.textMuted, fontSize: 10, fontWeight: 600, lineHeight: 1.35, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
            CPU · {policy}
          </span>
        )}

        <Focusable
          data-testid="desktop-power-metrics"
          role="group"
          aria-label={t("desktop.power.metrics")}
          onActivate={() => {}}
          noFocusRing
          style={metricGrid}
        >
          {telemetry?.cpu_watts != null && (
            <Metric wide testId="desktop-metric-cpu-draw" label={t("desktop.cpu.draw")}
              value={metricText(telemetry.cpu_watts, "W", unavailable)} />
          )}
          <Metric testId="desktop-metric-gpu-draw" label={t("desktop.gpu.draw")}
            value={metricText(telemetry?.gpu_watts ?? null, "W", unavailable)} />
          <Metric label={t("desktop.gpu.clock")}
            value={clockText(telemetry?.gpu_clock_mhz ?? null, t("desktop.metric.idle"), unavailable)} />
          <Metric wide label={t("desktop.vram")}
            value={vram.total ? `${vram.value} / ${vram.total}` : vram.value} progress={vram.fraction} />
        </Focusable>

        <span style={{ fontSize: 10, lineHeight: 1.35, color: theme.color.textMuted }}>{t("desktop.power.free.note")}</span>
      </div>
    </PanelSectionRow>
  );
};
