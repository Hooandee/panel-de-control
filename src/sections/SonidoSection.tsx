import { CSSProperties, FC, ReactNode, useRef } from "react";
import { Focusable, PanelSectionRow, ToggleField } from "@decky/ui";
import {
  LuArrowLeftRight, LuAudioLines, LuBell, LuHeadphones, LuMaximize2, LuMic, LuMusic, LuPause,
  LuPlay, LuPlus, LuShieldCheck, LuSparkles, LuTriangleAlert, LuVolume2, LuWaves, LuX,
} from "react-icons/lu";

import { useI18n } from "../i18n";
import { theme } from "../theme";
import { themeSizeOverride } from "../system/themeTokens";
import { useEq } from "../audio/useEq";
import { refocusWhenRemoved } from "../navigation/refocusWhenRemoved";
import {
  audioOperationalView,
  balanceLabel,
  GAIN_MAX,
  GAIN_MIN,
  toneCeiling,
  toneLevel,
  ToneRegion,
} from "../audio/logic";
import { ProfileSelector } from "../components/ProfileSelector";
import { ContainedSlider } from "../components/ContainedSlider";
import { Collapsible } from "../components/Collapsible";
import { EqCurveGraph } from "../components/EqCurveGraph";
import { openEqCurveModal } from "../components/EqCurveModal";
import { openSaveProfileModal } from "../components/SaveProfileModal";
import { segmentGroupStyle, segmentItemStyle } from "../components/segmented";

const TONE_ICON: Record<ToneRegion, ReactNode> = {
  graves: <LuWaves size={14} />,
  voces: <LuMic size={14} />,
  agudos: <LuBell size={14} />,
};
const ZONE_BAND: Record<ToneRegion, number> = { graves: 2, voces: 6, agudos: 8 };
const TEST_ICON: Record<string, ReactNode> = {
  bass: <LuWaves size={12} />,
  voice: <LuMic size={12} />,
  treble: <LuBell size={12} />,
  full: <LuMusic size={12} />,
};

/** Sonido: system audio EQ. Curated per-machine presets up front, a full 10-band
 *  graphic EQ folded below. Independent curve per output route (speaker/headphone),
 *  per-game or global. Honest when the host has no PipeWire EQ support. */
export const SonidoSection: FC = () => {
  const { t } = useI18n();
  const {
    state, scope, game, onScope, onEnable, onPreset, onBands, onTone, onLoudness, onBalance, onGuard,
    onReset, onTest, onSaveProfile, onApplyProfile, onDeleteProfile, refresh,
  } = useEq();
  const profileChips = useRef(new Map<string, HTMLElement>());
  const deleteProfile = (name: string) => {
    refocusWhenRemoved(profileChips.current.get(name) ?? null);
    onDeleteProfile(name);
  };

  if (!state) return null;

  if (!state.supported) {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: theme.space.section }}>
        {state.enabled && (
          <PanelSectionRow>
            <ToggleField
              label={t("audio.enable")}
              description={t("audio.enable.desc")}
              checked
              onChange={onEnable}
            />
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>
            {t("audio.unsupported")}
          </div>
        </PanelSectionRow>
      </div>
    );
  }

  const chip = (on: boolean): CSSProperties => ({
    ...segmentItemStyle(on),
    padding: "6px 12px",
    whiteSpace: "nowrap",
  });

  const presetLabel = (id: string) =>
    id === "device_tuned"
      ? t("audio.preset.device_tuned", { device: state.device_name })
      : t(`audio.preset.${id}`);

  const isHeadphone = state.route === "headphone";
  const guarded = !isHeadphone && state.guard;
  const ceilings = isHeadphone ? undefined : state.safe_limits.bands;

  const bal = balanceLabel(state.balance);
  const operationalView = audioOperationalView(
    state.enabled,
    state.active,
    state.last_apply?.ok ?? null,
  );
  const balanceReadout =
    bal.side === "center"
      ? t("audio.balance.centered")
      : `${t(`audio.balance.${bal.side}`)} ${bal.amount}%`;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.section }}>
      <ProfileSelector
        scope={scope}
        gameName={game?.name ?? null}
        hasGameProfile={state.has_game_profile}
        globalLabel={t("tdp.scope.global")}
        inheritHint={t("audio.inherit")}
        onScope={onScope}
      />

      <PanelSectionRow>
        <ToggleField
          label={t("audio.enable")}
          description={t("audio.enable.desc")}
          checked={state.enabled}
          onChange={onEnable}
        />
      </PanelSectionRow>

      {operationalView.showApplyWarning && (
        <div
          style={{
            display: "flex",
            alignItems: "flex-start",
            gap: 7,
            color: theme.color.warn,
            fontSize: theme.font.caption,
            lineHeight: 1.4,
          }}
        >
          <LuTriangleAlert size={14} style={{ flexShrink: 0, marginTop: 1 }} />
          {t("audio.apply.unconfirmed")}
        </div>
      )}

      {operationalView.showControls && (
        <>
          {/* Active output route (auto-detected) — the curve you edit follows it. */}
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 6,
              fontSize: theme.font.caption,
              color: theme.color.textMuted,
            }}
          >
            {isHeadphone ? <LuHeadphones size={14} /> : <LuVolume2 size={14} />}
            <span style={{ color: theme.color.textPrimary }}>
              {isHeadphone ? t("audio.route.headphone") : t("audio.route.speaker")}
            </span>
            <span
              style={{
                fontSize: themeSizeOverride("fontCaption") ?? 9,
                color: theme.color.ok,
                border: `1px solid ${theme.color.ok}`,
                borderRadius: theme.shape.chip,
                padding: "0 5px",
              }}
            >
              {t("audio.route.auto")}
            </span>
          </div>

          <Collapsible
            id="audioTest"
            icon={<LuPlay size={15} />}
            title={t("audio.test.title")}
            summary={
              state.test_playing && state.test_sample
                ? t(`audio.test.${state.test_sample}`)
                : undefined
            }
          >
            <Focusable flow-children="grid" style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
              {state.test_samples.map((s) => {
                const on = state.test_playing && state.test_sample === s;
                return (
                  <Focusable
                    key={s}
                    style={{ ...chip(on), display: "flex", alignItems: "center", gap: 5, padding: "6px 12px" }}
                    onActivate={() => onTest(s)}
                    onClick={() => onTest(s)}
                  >
                    {on ? <LuPause size={12} /> : TEST_ICON[s]}
                    {t(`audio.test.${s}`)}
                  </Focusable>
                );
              })}
            </Focusable>
          </Collapsible>

          {/* Curated presets — the device-tuned one is the hero (first). */}
          <Focusable flow-children="grid" style={{ ...segmentGroupStyle, flexWrap: "wrap", gap: 6, background: "none", padding: 0 }}>
            {state.presets.map((p) => {
              const on = state.preset === p.id;
              return (
                <Focusable
                  key={p.id}
                  style={chip(on)}
                  onActivate={() => onPreset(p.id)}
                  onClick={() => onPreset(p.id)}
                >
                  <span style={{ display: "flex", alignItems: "center", gap: 4 }}>
                    {p.id === "device_tuned" && (
                      <LuSparkles
                        size={12}
                        color={on ? theme.color.textPrimary : theme.color.accent}
                      />
                    )}
                    {presetLabel(p.id)}
                  </span>
                </Focusable>
              );
            })}
          </Focusable>

          {state.preset === "device_tuned" &&
            state.presets.find((p) => p.id === "device_tuned")?.tuned === false && (
              <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted, marginTop: -4 }}>
                {t("audio.preset.device_tuned.base")}
              </div>
            )}

          {/* My profiles — named curves the user saves and reuses across games. */}
          <div>
            <div style={{ fontSize: themeSizeOverride("fontCaption") ?? 10, letterSpacing: ".08em", textTransform: "uppercase", color: theme.color.textMuted, margin: "2px 2px 6px" }}>
              {t("audio.profile.mine")}
            </div>
            <Focusable flow-children="grid" style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
              {state.profiles.map((pr) => {
                const active =
                  pr.bass === state.bass &&
                  pr.gains.length === state.gains.length &&
                  pr.gains.every((g, i) => g === state.gains[i]);
                return (
                <span
                  key={pr.name}
                  ref={(node) => { if (node) profileChips.current.set(pr.name, node); else profileChips.current.delete(pr.name); }}
                  style={{ ...chip(active), display: "inline-flex", alignItems: "center", gap: 6, paddingRight: 6 }}
                >
                  <Focusable
                    style={{ cursor: "pointer" }}
                    onActivate={() => onApplyProfile(pr.name)}
                    onClick={() => onApplyProfile(pr.name)}
                  >
                    {pr.name}
                  </Focusable>
                  <Focusable
                    data-pdc-part="icon-action"
                    style={{ display: "flex", cursor: "pointer", color: theme.color.textMuted }}
                    onActivate={() => deleteProfile(pr.name)}
                    onClick={() => deleteProfile(pr.name)}
                    title={t("audio.profile.delete")}
                  >
                    <LuX size={12} />
                  </Focusable>
                </span>
                );
              })}
              <Focusable
                style={{ ...chip(false), display: "inline-flex", alignItems: "center", gap: 4 }}
                onActivate={() => openSaveProfileModal(game?.name ?? "", onSaveProfile)}
                onClick={() => openSaveProfileModal(game?.name ?? "", onSaveProfile)}
              >
                <LuPlus size={12} />
                {t("audio.profile.saveCurrent")}
              </Focusable>
            </Focusable>
          </div>

          <div>
            <div style={{ fontSize: themeSizeOverride("fontCaption") ?? 10, letterSpacing: ".08em", textTransform: "uppercase", color: theme.color.textMuted, margin: "2px 2px 6px" }}>
              {t("audio.tone")}
            </div>
            {(["graves", "voces", "agudos"] as ToneRegion[]).map((region) => {
              const level = toneLevel(state.gains, region);
              const cap = ceilings ? toneCeiling(region, ceilings) : GAIN_MAX;
              const over = !isHeadphone && !state.guard && level > cap;
              return (
                <ContainedSlider
                  key={region}
                  label={
                    <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                      {TONE_ICON[region]}
                      {t(`audio.tone.${region}`)}
                      {over && (
                        <LuTriangleAlert size={12} color={theme.color.danger} title={t("audio.guard.risk")} />
                      )}
                    </span>
                  }
                  value={guarded ? Math.min(level, cap) : level}
                  min={GAIN_MIN}
                  max={guarded ? cap : GAIN_MAX}
                  step={1}
                  showValue
                  onChange={(v) => onTone(region, v)}
                />
              );
            })}
          </div>

          {!isHeadphone && (
            <PanelSectionRow>
              <ToggleField
                label={
                  <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    <LuShieldCheck size={14} />
                    {t("audio.guard")}
                  </span>
                }
                description={state.guard ? t("audio.guard.desc") : t("audio.guard.off")}
                checked={state.guard}
                onChange={onGuard}
              />
            </PanelSectionRow>
          )}

          <Collapsible
            id="audioAdvanced"
            icon={<LuAudioLines size={15} />}
            title={t("audio.advanced")}
            summary={presetLabel(state.preset)}
            action={
              <Focusable
                data-pdc-part="icon-action"
                style={{ display: "flex", alignItems: "center", padding: 4, borderRadius: theme.shape.control, color: theme.color.textMuted, cursor: "pointer" }}
                onActivate={() => openEqCurveModal(refresh)}
                onClick={() => openEqCurveModal(refresh)}
                title={t("audio.fullscreen")}
                aria-label={t("audio.fullscreen")}
              >
                <LuMaximize2 size={16} />
              </Focusable>
            }
          >
            <EqCurveGraph
              gains={state.gains}
              editable
              onChange={onBands}
              ceilings={ceilings}
              guard={guarded}
              zones={(["graves", "voces", "agudos"] as ToneRegion[]).map((r) => ({
                label: t(`audio.tone.${r}`),
                band: ZONE_BAND[r],
              }))}
              yTitle={t("audio.axis.y")}
            />
            <Focusable
              style={{ ...chip(false), textAlign: "center", marginTop: 10 }}
              onActivate={onReset}
              onClick={onReset}
            >
              {t("audio.reset")}
            </Focusable>
          </Collapsible>

          <PanelSectionRow>
            <ToggleField
              label={t("audio.loudness")}
              description={t("audio.loudness.desc")}
              checked={state.loudness}
              onChange={onLoudness}
            />
          </PanelSectionRow>

          <div>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                margin: "2px 2px 6px",
              }}
            >
              <span style={{ display: "flex", alignItems: "center", gap: 5, fontSize: themeSizeOverride("fontCaption") ?? 10, letterSpacing: ".08em", textTransform: "uppercase", color: theme.color.textMuted }}>
                <LuArrowLeftRight size={12} />
                {t("audio.balance")}
              </span>
              {bal.side !== "center" && (
                <Focusable
                  style={{ cursor: "pointer", color: theme.color.accent, fontSize: theme.font.caption }}
                  onActivate={() => onBalance(0)}
                  onClick={() => onBalance(0)}
                >
                  {t("audio.balance.center")}
                </Focusable>
              )}
            </div>
            <ContainedSlider
              label={balanceReadout}
              value={state.balance}
              min={-100}
              max={100}
              step={5}
              onChange={onBalance}
            />
          </div>
        </>
      )}
    </div>
  );
};
