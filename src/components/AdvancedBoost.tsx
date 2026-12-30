import { CSSProperties, FC, useState } from "react";
import { Focusable, SliderField } from "@decky/ui";
import { LuChevronDown, LuChevronRight } from "react-icons/lu";

import { Levels, LevelBound, BoostMode, PowerDraw, SteamDeckPptState } from "../api";
import { useI18n } from "../i18n";
import { offsetOf } from "../tdp/logic";
import { MarqueeText } from "./MarqueeText";
import { segmentGroupStyle, segmentItemStyle } from "./segmented";
import { theme } from "../theme";

interface AdvancedBoostProps {
  gamePeak?: PowerDraw["game_peak"];
  levels: Levels;
  mode: BoostMode;
  bounds: { pl2?: LevelBound; pl3?: LevelBound };
  ppt?: SteamDeckPptState | null;
  biosNoticeAbove?: number | null;
  onSetMode: (mode: BoostMode) => void;
  onSetLevels: (off2: number, off3: number) => void;
}

const MODES: BoostMode[] = ["estable", "auto", "custom"];

export const AdvancedBoost: FC<AdvancedBoostProps> = ({
  gamePeak,
  levels,
  mode,
  bounds,
  ppt = null,
  biosNoticeAbove = null,
  onSetMode,
  onSetLevels,
}) => {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);

  const off2 = offsetOf(levels.pl2, levels.pl1);
  const off3 = offsetOf(levels.pl3, levels.pl2);
  // A chip without the slow rail must not leave a hidden floor under the fast one.
  const fastBase = bounds.pl2 ? levels.pl2 : levels.pl1;
  const heldPl2 = Math.max(levels.pl2, bounds.pl2?.min ?? 0);
  const heldPl3 = Math.max(levels.pl3, bounds.pl3?.min ?? 0);

  const modeColor =
    mode === "estable" ? theme.color.ok : mode === "auto" ? theme.color.accent : theme.color.warn;
  const badge: CSSProperties = {
    fontSize: "var(--pdc-boost-caption, 12px)",
    padding: "var(--pdc-boost-badge-padding, 3px 8px)",
    lineHeight: 1.3,
    borderRadius: theme.shape.chip,
    color: modeColor,
    boxShadow: `inset 0 0 0 1px ${modeColor}`,
  };
  const Chevron = open ? LuChevronDown : LuChevronRight;
  const isDeckPpt = Boolean(ppt?.supported);
  const needsBios = isDeckPpt
    && mode === "custom"
    && biosNoticeAbove !== null
    && Math.max(levels.pl2, levels.pl3) > biosNoticeAbove;

  const railRow = (
    label: string,
    value: number,
    floor: number,
    bound: LevelBound | undefined,
    onChange: (v: number) => void,
  ) => {
    // Absolute rail watts. Guard a 0-width range (floor at the ceiling): a min==max
    // SliderField divides by zero and fires onChange(NaN), poisoning the levels.
    const max = Math.max(floor + 1, bound?.max ?? floor + 1);
    const val = Math.min(Math.max(floor, Number.isFinite(value) ? value : floor), max);
    return (
    <div style={{ marginTop: theme.space.sm }}>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: theme.font.caption }}>
        <span>{label}</span>
        <span style={{ color: theme.color.textMuted }}>{val} W</span>
      </div>
      {/* Steam's SliderField has a fixed intrinsic width (~panel width) + a
          Field margin:-16px that bleeds. A uniform scale(0.86) toward the centre
          shrinks it so it sits inside the card with margin even at max, keeping
          the handle round (scaleX alone made it oval); overflow clips the bleed. */}
      <div style={{ overflow: "hidden" }}>
        <div style={{ transform: "scale(0.86)" }}>
          <SliderField
            value={val}
            min={floor}
            max={max}
            step={1}
            onChange={onChange}
          />
        </div>
      </div>
    </div>
    );
  };

  return (
    <div data-pdc-part="boost-card" style={{
      ...theme.card,
      padding: theme.space.md,
      marginTop: theme.space.sm,
      marginBottom: theme.space.card,
      overflow: "hidden",
    }}>
      <Focusable
        data-pdc-part="boost-header"
        style={{ display: "flex", flexDirection: "column", alignItems: "stretch", gap: "var(--pdc-boost-gap, 8px)", padding: "var(--pdc-boost-header-padding, 8px)", height: "auto", minWidth: 0, boxSizing: "border-box", cursor: "pointer" }}
        onActivate={() => setOpen((o) => !o)}
        onClick={() => setOpen((o) => !o)}
      >
        <span data-pdc-part="boost-title" style={{ display: "flex", alignItems: "center", gap: theme.space.sm, minWidth: 0 }}>
          <Chevron size={16} color={theme.color.textMuted} />
          <span>{t(isDeckPpt ? "tdp.deckPpt.title" : "tdp.boost.title")}</span>
        </span>
        <span data-pdc-part="boost-badges" style={{ display: "flex", flexWrap: "wrap", gap: theme.space.xs, paddingLeft: 16 + theme.space.sm }}>
          {isDeckPpt && <span style={{ ...badge, color: theme.color.warn, boxShadow: `inset 0 0 0 1px ${theme.color.warn}` }}>{t("tdp.deckPpt.experimental")}</span>}
          <span style={badge}>{t(`tdp.boost.mode.${mode}`)}</span>
        </span>
      </Focusable>

      {open && (
        <>
          <div style={{ fontSize: "var(--pdc-boost-caption, 12px)", color: theme.color.textMuted, marginTop: theme.space.sm }}>
            {isDeckPpt ? t("tdp.deckPpt.hint") : t(`tdp.boost.hint.${mode}`)}
            {!isDeckPpt && gamePeak && (
              <div style={{ marginTop: theme.space.xs }}>
                {t("tdp.boost.gamePeak", { watts: gamePeak.watts, pl1: gamePeak.pl1 })}
              </div>
            )}
          </div>

          <Focusable data-pdc-part="boost-modes" flow-children="row" style={{ ...segmentGroupStyle, gap: theme.space.sm, marginTop: theme.space.sm }}>
            {MODES.map((m) => (
              <Focusable
                key={m}
                data-pdc-part="boost-mode"
                style={{
                  ...segmentItemStyle(m === mode),
                  flex: m === "auto" ? "0.65 1 0" : m === "custom" ? "1.3 1 0" : "1.15 1 0",
                  minWidth: 0,
                  padding: "var(--pdc-boost-mode-padding, 10px 4px)",
                  minHeight: "var(--pdc-boost-mode-height, 40px)",
                  boxSizing: "border-box",
                  fontSize: "var(--pdc-boost-caption, 12px)",
                  lineHeight: 1.15,
                }}
                onActivate={() => onSetMode(m)}
                onClick={() => onSetMode(m)}
              >
                <MarqueeText
                  text={t(isDeckPpt && m === "estable" ? "tdp.deckPpt.off" : `tdp.boost.mode.${m}`)}
                  alignWhenFits="center"
                />
              </Focusable>
            ))}
          </Focusable>

          {/* Resulting rails: the watts the firmware actually holds, for any mode. */}
          <div style={{
            display: "flex", justifyContent: "space-between",
            fontSize: "var(--pdc-boost-caption, 12px)", color: theme.color.textMuted, marginTop: theme.space.md,
          }}>
            <span>{isDeckPpt ? "SlowPPT" : "SPPT"} {heldPl2} W</span>
            <span>{isDeckPpt ? "FastPPT" : "FPPT"} {heldPl3} W</span>
          </div>

          {isDeckPpt && mode !== "estable" && ppt && (
            <div style={{ fontSize: "var(--pdc-boost-caption, 12px)", color: theme.color.textMuted, marginTop: theme.space.xs }}>
              {t("tdp.deckPpt.applied", {
                slow: ppt.applied.slow ?? "—",
                fast: ppt.applied.fast ?? "—",
              })}
            </div>
          )}

          {needsBios && (
            <div style={{ fontSize: "var(--pdc-boost-caption, 12px)", color: theme.color.warn, marginTop: theme.space.xs }}>
              {t("tdp.deckPpt.biosRequired")}
            </div>
          )}

          {mode === "custom" && (
            <>
              {bounds.pl2 && railRow(isDeckPpt ? "SlowPPT" : t("tdp.level.slow"), levels.pl2, Math.max(levels.pl1, bounds.pl2.min), bounds.pl2, (v) => onSetLevels(Math.max(0, v - levels.pl1), off3))}
              {bounds.pl3 && railRow(isDeckPpt ? "FastPPT" : t("tdp.level.fast"), levels.pl3, Math.max(fastBase, bounds.pl3.min), bounds.pl3, (v) => onSetLevels(bounds.pl2 ? off2 : 0, Math.max(0, v - fastBase)))}
            </>
          )}
        </>
      )}
    </div>
  );
};
