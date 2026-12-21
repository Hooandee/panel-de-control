import { useEffect, useRef, useState, type FC } from "react";
import { ContainedSlider } from "../components/ContainedSlider";
import type { MakoFgMode, MakoProfile } from "../api";
import { FlowScale } from "./FlowScale";
import { useI18n } from "../i18n";
import { ListCard, ListRow, PickerButton } from "./parts";

const MULTIPLIERS = [2, 3, 4, 5] as const;
const FLOWS = ["quality", "balanced", "performance", "fastest", "manual"] as const;
const FG_MODES: MakoFgMode[] = ["quality", "balanced", "performance", "extra-performance"];
const SHADER_EFFECTS = ["vibrance", "clarity", "sepia", "monochrome"] as const;

export const MakoControls: FC<{
  profile: MakoProfile;
  disabled: boolean;
  duo: boolean;
  showHdr?: boolean;
  shadersSupported?: boolean;
  shaderInstallBlocked?: boolean;
  /** Lossless Scaling 4 on Mako: LSFG 4.0 has neither MAKO FG modes nor a lighter variant, and shaders stay with Mako. */
  lossless4?: boolean;
  appid: string;
  onChange: (config: MakoProfile) => void;
}> = ({ profile, disabled, duo, showHdr = false, shadersSupported = false, shaderInstallBlocked = false, lossless4 = false, appid, onChange }) => {
  const { t } = useI18n();
  const [target, setTarget] = useState(profile.target_fps);
  const pending = useRef<ReturnType<typeof setTimeout> | null>(null);
  const cancel = () => { if (pending.current !== null) clearTimeout(pending.current); pending.current = null; };
  useEffect(() => { setTarget(profile.target_fps); return cancel; }, [appid, profile]);
  useEffect(() => { if (disabled) cancel(); }, [disabled]);
  const change = (next: MakoProfile) => { cancel(); onChange({ ...next, target_fps: target }); };
  const slide = (value: number) => {
    if (disabled) return;
    const next = Math.max(30, Math.min(240, Math.round(value)));
    setTarget(next);
    cancel();
    pending.current = setTimeout(() => { pending.current = null; onChange({ ...profile, target_fps: next }); }, 350);
  };
  const mako5 = profile.engine === 5 && !lossless4;
  return <ListCard>
    {mako5 && <PickerButton duo={duo} controlId={`${appid}:mako-fg-mode`} showLabel label={t("up.mako.fgMode")}
      value={profile.fg_mode ?? "balanced"} disabled={disabled}
      options={FG_MODES.map(mode => ({ value: mode, label: t(`up.mako.fgMode.${mode}`) }))}
      onChange={fg_mode => change({ ...profile, fg_mode })} />}
    <PickerButton duo={duo} controlId={`${appid}:mako-mode`} showLabel label={t("up.mako.mode")}
      value={profile.mode} disabled={disabled}
      options={(["fixed", "adaptive"] as const).map(mode => ({ value: mode, label: t(`up.mako.${mode}`) }))}
      onChange={mode => change({ ...profile, mode })} />
    {profile.mode === "fixed" ? <PickerButton duo={duo} controlId={`${appid}:mako-multiplier`} showLabel label={t("up.lsfg.multiplier")}
      value={String(profile.multiplier)} disabled={disabled}
      options={MULTIPLIERS.map(multiplier => ({ value: String(multiplier), label: `×${multiplier}` }))}
      onChange={value => change({ ...profile, multiplier: Number(value) as MakoProfile["multiplier"] })} /> : <>
      <ContainedSlider label={t("up.mako.target")} value={target} min={30} max={240} step={1}
        showValue disabled={disabled} bottomSeparator="none" onChange={slide} />
      <PickerButton duo={duo} controlId={`${appid}:mako-max`} showLabel label={t("up.mako.max")}
        value={String(profile.max_multiplier)} disabled={disabled}
        options={MULTIPLIERS.map(multiplier => ({ value: String(multiplier), label: `×${multiplier}` }))}
        onChange={value => change({ ...profile, max_multiplier: Number(value) as MakoProfile["max_multiplier"] })} />
    </>}
    <PickerButton duo={duo} controlId={`${appid}:mako-flow`} showLabel label={t("up.lsfg.flow")}
      value={profile.flow} disabled={disabled}
      options={FLOWS.map(flow => ({ value: flow, label: t(`up.lsfg.flow.${flow}`) }))}
      onChange={flow => change({ ...profile, flow })} />
    {profile.flow === "manual" && <FlowScale appid={appid} value={profile.flow_scale ?? 0.75} disabled={disabled}
      onCommit={flow_scale => change({ ...profile, flow_scale })} />}
    {!mako5 && !lossless4 && <ListRow label={t("up.lsfg.light")} caption={t("up.lsfg.lightHint")} on={profile.performance} disabled={disabled}
      onPress={() => change({ ...profile, performance: !profile.performance })} />}
    {showHdr && <ListRow label={t("up.mako.hdr")} caption={t("up.mako.hdrHint")} on={!!profile.hdr} disabled={disabled}
      onPress={() => change({ ...profile, hdr: !profile.hdr })} />}
    {mako5 && shadersSupported && <>
      <ListRow label={t("up.mako.shaders")} caption={t(shaderInstallBlocked ? "up.mako.shadersCloseGame" : "up.mako.shadersHint")}
        on={!!profile.shaders_enabled} disabled={disabled || shaderInstallBlocked}
        onPress={() => change({ ...profile, shaders_enabled: !profile.shaders_enabled })} />
      {profile.shaders_enabled && <PickerButton duo={duo} controlId={`${appid}:mako-shader-effect`} showLabel
        label={t("up.mako.shaders.effect")} value={profile.shader_effect ?? "vibrance"} disabled={disabled || shaderInstallBlocked}
        options={SHADER_EFFECTS.map(effect => ({ value: effect, label: t(`up.mako.shaders.${effect}`) }))}
        onChange={shader_effect => change({ ...profile, shader_effect })} />}
    </>}
  </ListCard>;
};
