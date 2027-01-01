import { FC, useState } from "react";
import { Focusable, TextField } from "@decky/ui";
import { LuChevronDown, LuChevronRight } from "react-icons/lu";

import { useI18n } from "../i18n";
import { theme } from "../theme";
import { themeSizeOverride } from "../system/themeTokens";
import { ValuePills } from "./LaunchPills";
import { LaunchEditor } from "../launch/useLaunchEditor";
import { LaunchTools, Pill, freeTextValue, isPillAvailable, pillLabel, pillDesc, pillHelp, selectionForPill } from "../launch/catalog";
import { GpuGen } from "../launch/proton";

/** A round on/off switch matching the section's visual language. */
const RowSwitch: FC<{ label: string; active: boolean; disabled?: boolean; onToggle: () => void }> = ({ label, active, disabled, onToggle }) => {
  const track = disabled ? "rgba(255,255,255,0.12)" : active ? theme.color.accent : "rgba(255,255,255,0.14)";
  const knob = active && !disabled ? theme.color.onAccent : "rgba(255,255,255,0.55)";
  const body = (
    <div style={{ width: 38, height: 22, borderRadius: theme.shape.chip, background: track, position: "relative", flexShrink: 0 }}>
      <div style={{ position: "absolute", top: 2, [active ? "right" : "left"]: 2, width: 18, height: 18, borderRadius: theme.shape.round, background: knob }} />
    </div>
  );
  if (disabled) return body;
  return (
    <Focusable role="switch" aria-checked={active} aria-label={label} style={{ cursor: "pointer" }} onActivate={onToggle} onClick={onToggle}>
      {body}
    </Focusable>
  );
};

const Badge: FC<{ text: string; accent?: boolean }> = ({ text, accent }) => (
  <span
    style={{
      fontSize: themeSizeOverride("fontCaption") ?? 9,
      color: accent ? theme.color.onAccent : theme.color.textMuted,
      background: accent ? theme.color.accent : "transparent",
      boxShadow: accent ? "none" : `inset 0 0 0 1px ${theme.color.hairline}`,
      borderRadius: theme.shape.chip,
      padding: "1px 6px",
    }}
  >
    {text}
  </span>
);

/**
 * One launch-option as a row: title (+ the real flag, small) and a plain-language
 * description. Tapping the text expands a longer explanation with an example.
 * Toggles get a switch; value pills a chip row; free-text pills a text field. An
 * unavailable pill (tool not installed) is dimmed with an honest badge.
 */
export const LaunchRow: FC<{ pill: Pill; ed: LaunchEditor; tools: LaunchTools; gpu: GpuGen; supportedEnvs: string[]; catalog: Pill[]; caveat?: string }> = ({ pill, ed, tools, gpu, supportedEnvs, catalog, caveat }) => {
  const { t } = useI18n();
  const [expanded, setExpanded] = useState(false);
  const available = isPillAvailable(pill, tools);
  const sel = selectionForPill(pill, ed.selections, gpu, supportedEnvs, catalog);
  const isValue = !!pill.options;
  const isText = !!pill.freeText;
  const isToggle = !isValue && !isText;
  const Chevron = expanded ? LuChevronDown : LuChevronRight;

  return (
    <div style={{ ...theme.card, padding: "10px 11px", marginBottom: theme.space.sm, opacity: available ? 1 : 0.55 }}>
      <Focusable flow-children="row" style={{ display: "flex", alignItems: "center", gap: theme.space.md }}>
        <Focusable
          style={{ flex: 1, minWidth: 0, cursor: "pointer" }}
          onActivate={() => setExpanded((e) => !e)}
          onClick={() => setExpanded((e) => !e)}
        >
          <div style={{ fontSize: theme.font.body, fontWeight: 500, color: theme.color.textPrimary, display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
            <Chevron size={14} color={theme.color.textMuted} style={{ flexShrink: 0 }} />
            {pillLabel(pill, t)}
            {pill.recommended && <Badge text={t("params.recommended")} accent />}
            {pill.raw && <span style={{ fontFamily: "monospace", fontSize: themeSizeOverride("fontCaption") ?? 10, color: theme.color.textMuted }}>{pill.raw}</span>}
            {!available && <Badge text={t("params.notInstalled")} />}
          </div>
          <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted, lineHeight: 1.4, marginLeft: 20 }}>{pillDesc(pill, t)}</div>
        </Focusable>
        {isToggle && <RowSwitch label={pillLabel(pill, t)} active={!!sel} disabled={!available && !sel} onToggle={() => ed.set(pill.id, !sel)} />}
      </Focusable>

      {expanded && (
        <div style={{ fontSize: theme.font.caption, color: theme.color.textPrimary, lineHeight: 1.5, marginLeft: 20, marginTop: theme.space.xs, opacity: 0.85 }}>
          {pillHelp(pill, t)}
        </div>
      )}

      {isValue && pill.options && (
        <div style={{ marginTop: theme.space.sm, marginLeft: 20 }}>
          <ValuePills
            offLabel={t("params.off")}
            options={pill.options.map((o) => ({ value: o.value, label: t(o.labelKey) }))}
            current={(sel as string | undefined) ?? null}
            onSelect={(v) => ed.set(pill.id, v)}
          />
        </div>
      )}

      {isText && (
        <div style={{ marginTop: theme.space.sm, marginLeft: 20 }}>
          <TextField
            value={typeof sel === "string" ? freeTextValue(sel) : ""}
            onChange={(e) => ed.set(pill.id, e.target.value || null)}
            placeholder={pill.placeholderKey ? t(pill.placeholderKey) : ""}
          />
          {ed.status === "invalid" && (
            <div role="alert" style={{ fontSize: theme.font.caption, color: theme.color.warn, lineHeight: 1.4, marginTop: theme.space.xs }}>{t("params.invalidText")}</div>
          )}
        </div>
      )}

      {caveat && (
        <div style={{ fontSize: theme.font.caption, color: theme.color.warn, display: "flex", gap: 6, alignItems: "flex-start", marginTop: theme.space.xs, marginLeft: 20 }}>
          <span>{caveat}</span>
        </div>
      )}
    </div>
  );
};

export const UnavailableFsrRow: FC<{ reason: string }> = ({ reason }) => {
  const { t } = useI18n();
  return (
    <div style={{ ...theme.card, padding: "10px 11px", marginBottom: theme.space.sm }}>
      <div style={{ display: "flex", alignItems: "center", gap: theme.space.md }}>
        <div style={{ flex: 1 }}>
          <div style={{ fontSize: theme.font.body, color: theme.color.textPrimary }}>{t("params.pill.fsr4")} <Badge text={t("params.fsr4.unavailable")} /></div>
          <div style={{ fontSize: theme.font.caption, color: theme.color.textMuted, lineHeight: 1.4 }}>{reason}</div>
        </div>
        <div role="switch" aria-checked={false} aria-disabled="true" aria-label={t("params.pill.fsr4")}>
          <RowSwitch label={t("params.pill.fsr4")} active={false} disabled onToggle={() => {}} />
        </div>
      </div>
    </div>
  );
};
