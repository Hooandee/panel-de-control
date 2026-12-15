import { FC, ReactNode, useEffect, useRef, useState } from "react";
import { PanelSectionRow, ToggleField, TextField, Spinner, Focusable } from "@decky/ui";
import { RemovableRow } from "../navigation/RemovableRow";
import { showModal } from "../navigation/showModal";
import {
  LuArrowUpLeft, LuArrowUpRight, LuArrowDownLeft, LuArrowDownRight,
  LuChevronUp, LuChevronDown, LuChevronRight, LuX, LuRotateCcw, LuRefreshCw,
  LuMinus, LuPlus, LuMoveVertical, LuCheck, LuPalette, LuSlidersHorizontal,
  LuSettings2, LuTriangleAlert, LuType, LuFlag,
} from "react-icons/lu";

import { useI18n } from "../i18n";
import { theme, themed } from "../theme";
import { useHud, useHudValues, type HudController } from "../mangohud/useHud";
import { canDrawOverGames } from "../platform/overGameComposition";
import type { HudSettings } from "../hud/core/types";
import { HudPreview } from "../components/HudPreview";
import { HudDisclosure } from "../components/HudDisclosure";
import { HudSliderRow } from "../components/HudSliderRow";
import { NoticeRow } from "../components/NoticeRow";
import { QamAction } from "../components/QamAction";
import { ColorPicker } from "../components/ColorPicker";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { openReportModal } from "../components/ReportModal";
import { OutlineAction } from "../components/OutlineAction";
import { ProfileSelector } from "../components/ProfileSelector";
import { ExperimentalBadge } from "../components/ExperimentalBadge";
import { segmentGroupStyle, segmentItemStyle } from "../components/segmented";
import { hasLocalEditor } from "../mangohud/editorUi";
import { switchHudMode } from "../hud/steam/modeSwitch";
import { HudShortcutRow, HudV2Block } from "../hud/ui/HudV2Block";
import { useHudRuntime, useHudView } from "../hud/ui/useHudRuntime";
import { steamOverlay } from "../mangohud/steamOverlay";
import {
  BlockGroup, COLOR_KEYS, ColorKey, GROUPS, HudItem, HudLayout, HudLocale, HudModel,
  HudPosition, ListRow, MetricId, SPACER_SIZES, TempUnit, PRESETS,
  addMetricItem, addSeparator, addSpacer, addTextItem, blockMetricIds, canLabel, hasBlock, hasMetric,
  isBlockGroup, isRequiredBlockMetric, listRows, moveRow, removeRow, setMetricLabel, setSpacerSizeAt, setTextAt,
  toggleMetricItem, matchingPresetKey,
} from "../mangohud/model";

const card = themed(() => ({ ...theme.card, minWidth: 0, padding: theme.space.md, overflow: "hidden" } as const));

const POSITIONS: { id: HudPosition; Icon: typeof LuArrowUpLeft }[] = [
  { id: "top-left", Icon: LuArrowUpLeft }, { id: "top-right", Icon: LuArrowUpRight },
  { id: "bottom-left", Icon: LuArrowDownLeft }, { id: "bottom-right", Icon: LuArrowDownRight },
];
const LAYOUTS: HudLayout[] = ["vertical", "horizontal"];
const HUD_LOCALES: HudLocale[] = ["es", "en"];
const TEMP_UNITS: TempUnit[] = ["c", "f"];

type AddEntry = { kind: "metric"; id: MetricId } | { kind: "block"; group: BlockGroup };

const rowKey = (row: ListRow): string => {
  switch (row.kind) {
    case "block": return `b:${row.group}`;
    case "text": return `t:${row.id}`;
    case "separator": return `s:${row.id}`;
    case "spacer": return `sp:${row.id}`;
    case "metric": return `m:${row.id}`;
  }
};

const Pill: FC<{ label: string; onClick: () => void }> = ({ label, onClick }) => (
  <QamAction
    onPress={onClick}
    style={{
      padding: "5px 10px", borderRadius: theme.shape.control, fontSize: theme.font.caption, cursor: "pointer",
      background: "transparent",
      color: theme.color.textPrimary,
      boxShadow: `inset 0 0 0 1px ${theme.color.hairline}`,
      whiteSpace: "nowrap",
    }}
  >
    {label}
  </QamAction>
);

const OutlineBtn: FC<{
  onClick: () => void | Promise<void>;
  expanded?: boolean;
  children: ReactNode;
}> = ({ onClick, expanded, children }) => (
  <QamAction
    part={expanded === undefined ? undefined : "disclosure"}
    onPress={onClick}
    expanded={expanded}
    style={{
      flex: 1, display: "flex", alignItems: "center", justifyContent: "center", gap: 5,
      padding: "7px 8px", borderRadius: theme.shape.control, cursor: "pointer",
      fontSize: theme.font.caption, color: theme.color.accent,
      boxShadow: `inset 0 0 0 1px ${theme.color.hairline}`,
    }}
  >
    {children}
  </QamAction>
);

const BlockMetricOption: FC<{
  label: string;
  checked: boolean;
  onToggle: () => void;
  required?: boolean;
}> = ({ label, checked, onToggle, required = false }) => {
  const { t } = useI18n();
  const content = (
    <>
      <span
        style={{
          display: "flex", alignItems: "center", justifyContent: "center", width: 16, height: 16,
          flexShrink: 0, borderRadius: 4,
          background: checked ? theme.color.accent : "transparent",
          boxShadow: checked ? "none" : `inset 0 0 0 1px ${theme.color.hairline}`,
          color: theme.color.onAccent,
        }}
      >
        {checked ? <LuCheck size={11} /> : null}
      </span>
      <span
        style={{
          flex: 1,
          minWidth: 0,
          overflow: "hidden",
          textOverflow: "ellipsis",
          whiteSpace: "nowrap",
          fontSize: theme.font.body,
          color: checked ? theme.color.textPrimary : theme.color.textMuted,
        }}
      >
        {label}
      </span>
      {required && (
        <span
          style={{
            flexShrink: 0,
            padding: "2px 6px",
            borderRadius: theme.shape.chip,
            background: `rgba(${theme.color.accentRgb},0.12)`,
            color: theme.color.accent,
            fontSize: theme.font.caption,
            whiteSpace: "nowrap",
          }}
        >
          {t("hud.block.required")}
        </span>
      )}
    </>
  );
  const style = {
    display: "flex",
    alignItems: "center",
    gap: theme.space.sm,
    width: "100%",
    minWidth: 0,
    boxSizing: "border-box",
    padding: "6px 8px",
    borderRadius: theme.shape.control,
  } as const;

  if (required) {
    return (
      <div
        data-hud-required-metric
        role="checkbox"
        aria-checked="true"
        aria-disabled="true"
        aria-label={t("hud.block.requiredAccessible", { metric: label })}
        style={{ ...style, cursor: "default" }}
      >
        {content}
      </div>
    );
  }
  return (
    <QamAction
      onPress={onToggle}
      checked={checked}
      style={{ ...style, cursor: "pointer" }}
    >
      {content}
    </QamAction>
  );
};

const SectionLabel: FC<{ children: ReactNode }> = ({ children }) => (
  <span style={{ ...theme.sectionLabel }}>{children}</span>
);

const Note: FC<{ children: ReactNode }> = ({ children }) => (
  <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{children}</span>
);

const controlLabel = themed(() => ({
  fontSize: theme.font.caption,
  color: theme.color.textMuted,
} as const));

const HudLivePreview: FC<{ model: HudModel; unavailable?: readonly MetricId[] }> = ({ model, unavailable }) => {
  const values = useHudValues();
  return <HudPreview model={model} values={values} unavailable={unavailable} />;
};

const RowAction: FC<{
  label: string;
  disabled?: boolean;
  onPress: () => void;
  children: ReactNode;
}> = ({ label, disabled, onPress, children }) => (
  <QamAction
    part="icon-action"
    label={label}
    disabled={disabled}
    onPress={onPress}
    style={{
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
      width: 28,
      height: 28,
      flexShrink: 0,
      borderRadius: theme.shape.control,
      color: disabled ? theme.color.textMuted : theme.color.textPrimary,
      opacity: disabled ? 0.3 : 1,
      cursor: disabled ? "default" : "pointer",
    }}
  >
    {children}
  </QamAction>
);


// Steam fills its performance settings a moment after the QAM page mounts.
const STEAM_SETTING_RETRIES = 10;
const STEAM_SETTING_RETRY_MS = 1_000;
interface SteamMaster {
  steamMasterEnabled: boolean | null;
  setSteamMasterEnabled: (enabled: boolean | null) => void;
  activate: () => void;
  hide: () => void;
}

/** Steam's own overlay switch, which is what makes MangoHud draw; it fills in a moment after the QAM page mounts. */
function useSteamMaster(): SteamMaster {
  const overlayRequestRef = useRef(0);
  const [steamMasterEnabled, setSteamMasterEnabled] = useState<boolean | null>(
    () => steamOverlay.diagnostics().master_enabled,
  );
  useEffect(() => {
    if (steamMasterEnabled !== null) return undefined;
    let tries = 0;
    const timer = window.setInterval(() => {
      tries += 1;
      const enabled = steamOverlay.diagnostics().master_enabled;
      if (enabled !== null || tries >= STEAM_SETTING_RETRIES) {
        window.clearInterval(timer);
        if (enabled !== null) setSteamMasterEnabled(enabled);
      }
    }, STEAM_SETTING_RETRY_MS);
    return () => window.clearInterval(timer);
  }, [steamMasterEnabled]);
  const follow = (request: Promise<{ master_enabled: boolean | null }>) => {
    const ticket = ++overlayRequestRef.current;
    void request.then((result) => {
      if (ticket === overlayRequestRef.current) setSteamMasterEnabled(result.master_enabled);
    });
  };
  return {
    steamMasterEnabled,
    setSteamMasterEnabled,
    activate: () => follow(steamOverlay.ensureFullHudVisible()),
    hide: () => follow(steamOverlay.ensureHudHidden()),
  };
}

const ClassicHudSection: FC<{ hud: HudController; steam: SteamMaster }> = ({ hud, steam }) => {
  const { t } = useI18n();
  const {
    state,
    scope,
    game,
    onScope,
    setModel,
    reload,
    reloadStatus,
    saveStatus,
    reset,
    resolveConflict,
  } = hud;
  const { steamMasterEnabled, activate: activateSteamOverlay, hide: hideSteamOverlay } = steam;
  const [selected, setSelected] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  if (!state) {
    return (
      <PanelSectionRow>
        <Note>{t("hud.loading")}</Note>
      </PanelSectionRow>
    );
  }

  const m = state.model;
  const resetHud = () => {
    const wasEnabled = m.enabled;
    reset((remote) => {
      if (wasEnabled && !remote.model.enabled) hideSteamOverlay();
    });
  };
  const uniformTextSize = m.noSmallFont && m.fontSizeSecondary === m.fontSize;
  const presets = PRESETS;
  const patch = (p: Partial<HudModel>) => setModel({ ...m, ...p });
  const patchItems = (items: HudItem[]) => patch({ items });
  const setUniformTextSize = (uniform: boolean) => patch({
    noSmallFont: uniform,
    fontSizeSecondary: uniform
      ? m.fontSize
      : Math.max(6, Math.round(m.fontSize * 0.55)),
  });
  const setColor = (key: ColorKey, hex: string) => patch({ colors: { ...m.colors, [key]: hex } });

  const rows = listRows(m.items);
  const activePreset = matchingPresetKey(m.items, presets);

  const unavailable = state.unavailableMetrics ?? [];
  const addEntries = (groupKey: string, ids: MetricId[]): AddEntry[] => {
    if (isBlockGroup(groupKey)) {
      return hasBlock(m.items, groupKey) ? [] : [{ kind: "block", group: groupKey }];
    }
    return ids
      .filter((id) => !hasMetric(m.items, id) && !unavailable.includes(id))
      .map((id) => ({ kind: "metric", id }));
  };

  const finishAdding = (items: HudItem[], key: string) => {
    patchItems(items);
    setSelected(key);
    setAdding(false);
  };

  const add = (entry: AddEntry) => {
    const id: MetricId = entry.kind === "block" ? entry.group : entry.id;
    finishAdding(
      addMetricItem(m.items, id),
      entry.kind === "block" ? `b:${entry.group}` : `m:${id}`,
    );
  };
  const addText = () => {
    const id = `t${Date.now()}`;
    finishAdding(addTextItem(m.items, id, ""), `t:${id}`);
  };
  const addSep = () => {
    const id = `s${Date.now()}`;
    finishAdding(addSeparator(m.items, id), `s:${id}`);
  };
  const addSpace = () => {
    const id = `sp${Date.now()}`;
    finishAdding(addSpacer(m.items, id), `sp:${id}`);
  };

  const applyPreset = (key: string) =>
    patchItems([
      ...presets[key].map((id) => ({ kind: "metric" as const, id })),
      ...m.items.filter((it) => it.kind !== "metric"),
    ]);

  const labelOf = (id: MetricId): string => {
    const item = m.items.find((candidate) =>
      candidate.kind === "metric" && candidate.id === id
    );
    return item?.kind === "metric" ? item.label ?? "" : "";
  };

  const renderEditor = (r: ListRow) => {
    if (r.kind === "separator") return null;
    if (r.kind === "spacer") {
      return (
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
          <Focusable flow-children="row" style={{ ...segmentGroupStyle }}>
            {SPACER_SIZES.map((s) => (
              <QamAction
                key={s}
                onPress={() => patchItems(setSpacerSizeAt(m.items, r.index, s))}
                pressed={r.size === s}
                style={{ ...segmentItemStyle(r.size === s), flex: 1, padding: "5px 0" }}
              >
                {t(`hud.spacer.${s}`)}
              </QamAction>
            ))}
          </Focusable>
          <Note>{t("hud.elem.spacer.hint")}</Note>
        </div>
      );
    }
    if (r.kind === "text") {
      return (
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
          <TextField
            value={r.text}
            label={t("hud.elem.text.label")}
            onChange={(e) => patchItems(setTextAt(m.items, r.index, e.target.value))}
          />
          <Note>{t("hud.elem.value.textColor")}</Note>
        </div>
      );
    }
    if (r.kind === "block") {
      const groupName = t(`hud.color.${r.group}`);
      const metricsLabel = t("hud.block.metrics");
      return (
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
          <Note>{t("hud.block.hint")}</Note>
          <SectionLabel>{metricsLabel}</SectionLabel>
          <div
            role="group"
            aria-label={metricsLabel}
            style={{
              display: "flex",
              flexDirection: "column",
              gap: theme.space.xs,
              width: "100%",
              minWidth: 0,
              boxSizing: "border-box",
              padding: `${theme.space.xs}px ${theme.space.xs}px ${theme.space.xs}px ${theme.space.sm}px`,
              borderLeft: `2px solid rgba(${theme.color.accentRgb},0.35)`,
            }}
          >
            {blockMetricIds(r.group).filter((id) => !unavailable.includes(id)).map((id) => {
              const required = isRequiredBlockMetric(id);
              return (
                <BlockMetricOption
                  key={id}
                  label={required ? t(`hud.block.base.${r.group}`) : t(`hud.metric.${id}`)}
                  checked={required || hasMetric(m.items, id)}
                  required={required}
                  onToggle={() => patchItems(toggleMetricItem(m.items, id))}
                />
              );
            })}
          </div>
          {canLabel(r.group) ? (
            <TextField
              value={labelOf(r.group)}
              label={t("hud.elem.label")}
              onChange={(e) => patchItems(setMetricLabel(m.items, r.group, e.target.value))}
            />
          ) : null}
          <div style={{ display: "flex", alignItems: "center", gap: theme.space.sm }}>
            <ColorPicker label={t("hud.elem.groupColor", { group: groupName })} value={m.colors[r.group]} onChange={(hex) => setColor(r.group, hex)} />
            <Note>{t("hud.elem.groupColor", { group: groupName })}</Note>
          </div>
        </div>
      );
    }
    const id = r.id;
    const colorKey: ColorKey | null = id === "fps" ? "fps" : (id === "frametime" || id === "frame_timing") ? "frametime" : null;
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
        {canLabel(id) ? (
          <TextField
            value={labelOf(id)}
            label={t("hud.elem.label")}
            onChange={(e) => patchItems(setMetricLabel(m.items, id, e.target.value))}
          />
        ) : null}
        {colorKey ? (
          <div style={{ display: "flex", alignItems: "center", gap: theme.space.sm }}>
            <ColorPicker label={t(`hud.color.${colorKey}`)} value={m.colors[colorKey]} onChange={(hex) => setColor(colorKey, hex)} />
            <Note>{t(`hud.color.${colorKey}`)}</Note>
          </div>
        ) : (
          <Note>{t("hud.elem.value.textColor")}</Note>
        )}
      </div>
    );
  };

  const rowTitle = (r: ListRow): string => {
    if (r.kind === "block") return t(`hud.group.${r.group}`);
    if (r.kind === "text") return r.text || t("hud.elem.text.empty");
    if (r.kind === "separator") return t("hud.elem.separator");
    if (r.kind === "spacer") return `${t("hud.elem.spacer")} · ${t(`hud.spacer.${r.size}`)}`;
    return (canLabel(r.id) && labelOf(r.id)) || t(`hud.metric.${r.id}`);
  };

  const openReset = () => {
    showModal(
      <ConfirmDialog
        title={t("hud.reset.confirm.title")}
        desc={t("hud.reset.confirm.desc")}
        confirmLabel={t("hud.reset")}
        cancelLabel={t("hud.reset.cancel")}
        onConfirm={resetHud}
        icon={<LuRotateCcw size={18} />}
      />,
    );
  };

  return (
    <PanelSectionRow>
      <div
        data-testid="hud-stack"
        style={{
          display: "flex",
          flexDirection: "column",
          gap: theme.space.md,
          minWidth: 0,
          marginBottom: theme.space.card,
        }}
      >
        <div style={{ ...card, display: "flex", flexDirection: "column", gap: theme.space.sm }}>
          {game && (
            <ProfileSelector
              scope={scope}
              gameName={game.name}
              hasGameProfile={state.hasGameProfile}
              globalLabel={t("tdp.scope.global")}
              inheritHint={t("hud.inherit")}
              onScope={onScope}
            />
          )}
          <div style={{ display: "flex", justifyContent: "flex-end", minWidth: 0 }}>
            <ExperimentalBadge>
              {t("hud.experimental.badge")}
            </ExperimentalBadge>
          </div>
          <HudLivePreview model={m} unavailable={state.unavailableMetrics} />
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: theme.space.sm }}>
            <SectionLabel>{t("hud.title")}</SectionLabel>
            <span
              aria-live="polite"
              style={{
                padding: "3px 7px",
                borderRadius: theme.shape.chip,
                fontSize: theme.font.caption,
                color: state.applyStatus === "failed"
                    || state.applyStatus === "unavailable"
                    || state.applyStatus === "conflict"
                  ? theme.color.danger
                  : state.applyStatus === "reload_requested"
                    ? theme.color.accent
                    : state.applyStatus === "written" || state.applyStatus === "ambiguous"
                      ? theme.color.warn
                    : theme.color.textMuted,
                boxShadow: `inset 0 0 0 1px ${theme.color.hairline}`,
              }}
            >
              {t(`hud.status.${state.applyStatus}`)}
            </span>
          </div>
          {m.enabled && steamMasterEnabled === false && (
            <div
              style={{
                display: "flex",
                flexDirection: "column",
                gap: theme.space.sm,
                padding: theme.space.sm,
                minWidth: 0,
                borderRadius: theme.shape.container,
                background: `${theme.color.warn}14`,
                boxShadow: `inset 0 0 0 1px ${theme.color.warn}55`,
              }}
            >
              <Note>{t("hud.steam.hidden")}</Note>
              <OutlineBtn onClick={activateSteamOverlay}>
                {t("hud.steam.activate")}
              </OutlineBtn>
            </div>
          )}
          {m.enabled && steamMasterEnabled === null && (
            <Note>{t("hud.steam.unavailable")}</Note>
          )}
          <div aria-live="polite" style={{ display: "flex", gap: theme.space.sm }}>
            <OutlineBtn onClick={reload}>
              {reloadStatus === "busy" ? (
                <><Spinner style={{ width: 13, height: 13 }} /> {t("hud.reload.busy")}</>
              ) : reloadStatus === "ok" ? (
                <><LuCheck size={13} /> {t("hud.reload.ok")}</>
              ) : reloadStatus === "pending" ? (
                <><LuRefreshCw size={13} /> {t("hud.reload.pending")}</>
              ) : reloadStatus === "error" ? (
                <><LuTriangleAlert size={13} /> {t("hud.reload.error")}</>
              ) : (
                <><LuRefreshCw size={13} /> {t("hud.reload")}</>
              )}
            </OutlineBtn>
          </div>
          {state.capability === "inactive" ? (
            <Note>{t("hud.inactive")}</Note>
          ) : state.capability === "ambiguous" ? (
            <Note>{t("hud.ambiguous")}</Note>
          ) : state.capability === "unsupported" ? (
            <Note>{t("hud.unsupported")}</Note>
          ) : (
            <Note>{t("hud.show.hint")}</Note>
          )}
          {state.conflict && (
            <div
              style={{
                display: "flex",
                flexDirection: "column",
                gap: theme.space.sm,
                padding: theme.space.sm,
                minWidth: 0,
                borderRadius: theme.shape.container,
                background: "rgba(255,92,92,0.08)",
                boxShadow: `inset 0 0 0 1px ${theme.color.danger}55`,
              }}
            >
              <SectionLabel>{t("hud.conflict.title")}</SectionLabel>
              <Note>{t("hud.conflict.body", { path: state.conflict.path })}</Note>
              <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.sm, minWidth: 0 }}>
                <OutlineBtn onClick={() => resolveConflict("keep_external")}>
                  {t("hud.conflict.keepExternal")}
                </OutlineBtn>
                <OutlineBtn onClick={() => resolveConflict("use_pdc")}>
                  {t("hud.conflict.usePdc")}
                </OutlineBtn>
              </Focusable>
            </div>
          )}
          {saveStatus === "error" && <Note>{t("hud.save.error")}</Note>}
          <Focusable flow-children="row" style={{ display: "flex", gap: theme.space.sm, minWidth: 0 }}>
            {Object.keys(presets).map((key) => {
              const active = activePreset === key;
              return (
                <QamAction
                  key={key}
                  onPress={() => applyPreset(key)}
                  pressed={active}
                  style={{
                    flex: 1,
                    minWidth: 0,
                    textAlign: "center",
                    padding: "6px 4px",
                    borderRadius: theme.shape.control,
                    fontSize: theme.font.caption,
                    cursor: "pointer",
                    color: active ? theme.color.onAccent : theme.color.textPrimary,
                    background: active ? theme.color.accent : "transparent",
                    boxShadow: active ? "none" : `inset 0 0 0 1px ${theme.color.hairline}`,
                  }}
                >
                  {t(`hud.preset.${key}`)}
                </QamAction>
              );
            })}
          </Focusable>
        </div>

        <div style={{ ...card, display: "flex", flexDirection: "column", gap: theme.space.sm }}>
          <SectionLabel>{t("hud.size.section")}</SectionLabel>
          <HudSliderRow
            label={t("hud.size.general")}
            value={Math.round(m.fontScale * 100)}
            min={50}
            max={200}
            step={5}
            unit="multiplier"
            onChange={(v) => patch({ fontScale: v / 100 })}
          />
          <Note>{t("hud.size.general.hint")}</Note>
          <ToggleField
            label={t("hud.size.uniform")}
            checked={uniformTextSize}
            onChange={setUniformTextSize}
            bottomSeparator="none"
          />
          <Note>{t("hud.size.uniform.hint")}</Note>
        </div>

        <div style={{ ...card, display: "flex", flexDirection: "column", gap: theme.space.sm }}>
          <SectionLabel>{t("hud.elements")}</SectionLabel>
          <Note>{t("hud.elements.hint")}</Note>
          {rows.length === 0 && <Note>{t("hud.order.empty")}</Note>}
          {rows.map((r, i) => {
            const key = rowKey(r);
            const isSel = selected === key;
            const isBlock = r.kind === "block";
            const editable = hasLocalEditor(r);
            const blockIds = isBlock ? blockMetricIds(r.group).filter((id) => !unavailable.includes(id)) : [];
            const active = blockIds.filter((id) => hasMetric(m.items, id)).length;
            const title = (
              <>
                {editable && (
                  <LuChevronRight
                    size={12}
                    style={{
                      flexShrink: 0,
                      transform: isSel ? "rotate(90deg)" : "none",
                      transition: "transform 120ms",
                      color: isSel ? theme.color.accent : theme.color.textMuted,
                    }}
                  />
                )}
                <span style={{ flex: 1, minWidth: 0, fontSize: theme.font.body, fontWeight: isBlock ? 600 : 400, color: theme.color.textPrimary, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {rowTitle(r)}
                </span>
                {isBlock && (
                  <span style={{ flexShrink: 0, fontSize: theme.font.caption, color: theme.color.textMuted }}>{active}/{blockIds.length}</span>
                )}
              </>
            );
            return (
              <div
                key={key}
                style={{
                  display: "flex", flexDirection: "column", gap: theme.space.xs,
                  ...(isBlock
                    ? { padding: theme.space.xs, borderRadius: theme.shape.container, background: "rgba(255,255,255,0.03)", boxShadow: `inset 0 0 0 1px ${theme.color.hairline}` }
                    : {}),
                }}
              >
                <RemovableRow style={{ display: "flex", alignItems: "center", gap: theme.space.xs }}>
                  {editable ? (
                    <QamAction
                      part="disclosure"
                      onPress={() => setSelected(isSel ? null : key)}
                      expanded={isSel}
                      style={{
                        flex: 1, minWidth: 0, display: "flex", alignItems: "center", gap: 6, cursor: "pointer",
                        padding: "4px 6px", borderRadius: theme.shape.control,
                        background: isSel ? "rgba(255,255,255,0.05)" : "transparent",
                      }}
                    >
                      {title}
                    </QamAction>
                  ) : (
                    <div
                      style={{
                        flex: 1,
                        minWidth: 0,
                        display: "flex",
                        alignItems: "center",
                        gap: 6,
                        padding: "4px 6px",
                      }}
                    >
                      {title}
                    </div>
                  )}
                  <RowAction label={t("hud.move.up")} disabled={i === 0} onPress={() => patchItems(moveRow(m.items, i, -1))}><LuChevronUp size={14} /></RowAction>
                  <RowAction label={t("hud.move.down")} disabled={i === rows.length - 1} onPress={() => patchItems(moveRow(m.items, i, 1))}><LuChevronDown size={14} /></RowAction>
                  <RowAction label={t("hud.remove")} onPress={() => { patchItems(removeRow(m.items, i)); if (isSel) setSelected(null); }}><LuX size={13} /></RowAction>
                </RemovableRow>
                {editable && isSel && (
                  <div style={{ padding: theme.space.sm, borderRadius: theme.shape.inset, ...(isBlock ? {} : { boxShadow: `inset 0 0 0 1px ${theme.color.hairline}` }) }}>
                    {renderEditor(r)}
                  </div>
                )}
              </div>
            );
          })}

          <OutlineBtn onClick={() => setAdding((open) => !open)} expanded={adding}>
            {adding ? <LuX size={14} /> : <LuPlus size={14} />}
            {adding ? t("hud.close") : t("hud.add")}
          </OutlineBtn>
          {adding && (
            <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, padding: theme.space.sm, borderRadius: theme.shape.container, boxShadow: `inset 0 0 0 1px ${theme.color.hairline}` }}>
              {GROUPS.map((g) => {
                const entries = addEntries(g.key, g.ids);
                if (entries.length === 0) return null;
                return (
                  <div key={g.key} style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
                    <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{t(`hud.group.${g.key}`)}</span>
                    <Focusable flow-children="grid" style={{ display: "flex", flexWrap: "wrap", gap: theme.space.xs }}>
                      {entries.map((e) => (
                        <Pill
                          key={e.kind === "block" ? `b:${e.group}` : e.id}
                          label={e.kind === "block" ? t(`hud.group.${e.group}`) : t(`hud.metric.${e.id}`)}
                          onClick={() => add(e)}
                        />
                      ))}
                    </Focusable>
                  </div>
                );
              })}
              <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
                <OutlineBtn onClick={addText}><LuType size={13} /> {t("hud.elem.addText")}</OutlineBtn>
                <OutlineBtn onClick={addSep}><LuMinus size={13} /> {t("hud.elem.addSeparator")}</OutlineBtn>
                <OutlineBtn onClick={addSpace}><LuMoveVertical size={13} /> {t("hud.elem.addSpacer")}</OutlineBtn>
              </div>
            </div>
          )}
        </div>

      <HudDisclosure
        id="hud-appearance"
        icon={<LuSlidersHorizontal size={16} />}
        title={t("hud.style")}
        summary={`${t(`hud.layout.${m.layout}`)} · ${t(`hud.position.${m.position}`)}`}
        defaultOpen={false}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.md }}>
          <Note>{t("hud.style.scope")}</Note>
          <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, minWidth: 0 }}>
            <span style={controlLabel}>{t("hud.layout")}</span>
            <Focusable flow-children="row" style={{ ...segmentGroupStyle, width: "100%", minWidth: 0 }}>
              {LAYOUTS.map((l) => (
                <QamAction key={l} onPress={() => patch({ layout: l })} pressed={m.layout === l} style={{ ...segmentItemStyle(m.layout === l), flex: 1, padding: "5px 0" }}>
                  {t(`hud.layout.${l}`)}
                </QamAction>
              ))}
            </Focusable>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, minWidth: 0 }}>
            <span style={controlLabel}>{t("hud.position")}</span>
            <Focusable flow-children="grid" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: theme.space.xs, width: "100%" }}>
              {POSITIONS.map(({ id, Icon }) => {
                const active = m.position === id;
                return (
                  <QamAction
                    key={id}
                    part="icon-action"
                    label={t(`hud.position.${id}`)}
                    onPress={() => patch({ position: id })}
                    pressed={active}
                    style={{
                      display: "flex", alignItems: "center", justifyContent: "center", height: 32,
                      borderRadius: theme.shape.control, cursor: "pointer",
                      color: active ? theme.color.onAccent : theme.color.textPrimary,
                      background: active ? theme.color.accent : "transparent",
                      boxShadow: active ? "none" : `inset 0 0 0 1px ${theme.color.hairline}`,
                    }}
                  >
                    <Icon size={14} />
                  </QamAction>
                );
              })}
            </Focusable>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, minWidth: 0 }}>
            <span style={controlLabel}>{t("hud.tempUnit")}</span>
            <Focusable flow-children="row" style={{ ...segmentGroupStyle, width: "100%", minWidth: 0 }}>
              {TEMP_UNITS.map((u) => (
                <QamAction key={u} onPress={() => patch({ tempUnit: u })} pressed={m.tempUnit === u} style={{ ...segmentItemStyle(m.tempUnit === u), flex: 1, padding: "5px 0" }}>
                  {t(`hud.tempUnit.${u}`)}
                </QamAction>
              ))}
            </Focusable>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, minWidth: 0 }}>
            <span style={controlLabel}>{t("hud.locale")}</span>
            <Focusable flow-children="row" style={{ ...segmentGroupStyle, width: "100%", minWidth: 0 }}>
              {HUD_LOCALES.map((locale) => (
                <QamAction
                  key={locale}
                  onPress={() => patch({ locale })}
                  pressed={m.locale === locale}
                  style={{ ...segmentItemStyle(m.locale === locale), flex: 1, padding: "5px 0" }}
                >
                  {t(`hud.locale.${locale}`)}
                </QamAction>
              ))}
            </Focusable>
            <Note>{t("hud.locale.hint")}</Note>
          </div>

          <HudSliderRow label={t("hud.opacity")} value={Math.round(m.background.alpha * 100)} min={0} max={100} step={5} unit="percent" onChange={(v) => patch({ background: { ...m.background, alpha: v / 100 } })} />

          <ToggleField label={t("hud.textOutline")} checked={m.textOutline} onChange={(v) => patch({ textOutline: v })} bottomSeparator="none" />
          <ToggleField label={t("hud.roundCorners")} checked={m.background.roundCorners} onChange={(v) => patch({ background: { ...m.background, roundCorners: v } })} bottomSeparator="none" />
          <Note>{t("hud.style.hint")}</Note>
        </div>
      </HudDisclosure>

      <HudDisclosure
        id="hud-colors"
        icon={<LuPalette size={16} />}
        title={t("hud.colors")}
        summary={t("hud.colors.summary")}
        defaultOpen={false}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.md }}>
          <Note>{t("hud.colors.hint")}</Note>
          <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm, minWidth: 0 }}>
            {COLOR_KEYS.map((key) => (
              <div key={key} style={{ display: "flex", alignItems: "center", gap: theme.space.sm }}>
                <ColorPicker label={t(`hud.color.${key}`)} value={m.colors[key]} onChange={(hex) => setColor(key, hex)} />
                <Note>{t(`hud.color.${key}`)}</Note>
              </div>
            ))}
          </div>
        </div>
      </HudDisclosure>

      <HudDisclosure
        id="hud-advanced"
        icon={<LuSettings2 size={16} />}
        title={t("hud.advanced")}
        summary={t("hud.advanced.summary")}
        defaultOpen={false}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: theme.space.md }}>
          <HudSliderRow label={t("hud.cellpaddingY")} value={Math.round(m.cellpaddingY * 100)} min={-30} max={50} step={1} unit="signed-decimal" onChange={(v) => patch({ cellpaddingY: v / 100 })} />
          <HudSliderRow label={t("hud.textAlpha")} value={Math.round(m.alpha * 100)} min={0} max={100} step={5} unit="percent" onChange={(v) => patch({ alpha: v / 100 })} />
          <HudSliderRow label={t("hud.outlineThickness")} value={Math.round(m.textOutlineThickness * 10)} min={0} max={40} step={1} unit="decimal" onChange={(v) => patch({ textOutlineThickness: v / 10 })} />
          <HudSliderRow label={t("hud.offsetX")} value={m.offsetX} min={-200} max={200} step={2} unit="px" onChange={(v) => patch({ offsetX: v })} />
          <HudSliderRow label={t("hud.offsetY")} value={m.offsetY} min={-200} max={200} step={2} unit="px" onChange={(v) => patch({ offsetY: v })} />
          <ToggleField label={t("hud.compact")} checked={m.compact} onChange={(v) => patch({ compact: v })} bottomSeparator="none" />
          <ToggleField label={t("hud.noMargin")} checked={m.noMargin} onChange={(v) => patch({ noMargin: v })} bottomSeparator="none" />
          <Note>{t("hud.advanced.hint")}</Note>
        </div>
      </HudDisclosure>

        <QamAction
          onPress={openReset}
          style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 6, padding: "8px 0", borderRadius: theme.shape.control, cursor: "pointer", color: theme.color.textMuted, fontSize: theme.font.caption }}
        >
          <LuRotateCcw size={13} /> {t("hud.reset")}
        </QamAction>
      </div>
    </PanelSectionRow>
  );
};

const HudLoadFailed: FC<{ onRetry: () => void }> = ({ onRetry }) => {
  const { t } = useI18n();
  return (
    <PanelSectionRow>
      <NoticeRow tone="danger" action={{ label: t("hud2.retry"), onPress: onRetry }}>{t("hud2.loadError")}</NoticeRow>
    </PanelSectionRow>
  );
};

export const HudSection: FC = () => {
  const { t } = useI18n();
  const runtime = useHudRuntime();
  const view = useHudView(runtime);
  const hud = useHud();
  const steam = useSteamMaster();
  const [switching, setSwitching] = useState<HudSettings["mode"] | null>(null);
  const settings = view.state?.settings;

  const classicEnabled = hud.state?.model.enabled;
  const setClassicMaster = (enabled: boolean) => {
    hud.setEnabled(enabled);
    if (enabled) {
      steam.setSteamMasterEnabled(true);
      steam.activate();
    } else {
      steam.hide();
    }
  };
  const classic = (
    <>
      <PanelSectionRow>
        <ToggleField label={t("hud.show")} checked={classicEnabled === true} disabled={classicEnabled === undefined} onChange={setClassicMaster} bottomSeparator="none" />
      </PanelSectionRow>
      <ClassicHudSection hud={hud} steam={steam} />
    </>
  );
  if (!runtime) return classic;
  if (!settings) {
    return view.loadFailed
      ? (
        <>
          <HudLoadFailed onRetry={() => void runtime.reload()} />
          {classic}
        </>
      )
      : (
        <PanelSectionRow>
          <Note>{t("hud.loading")}</Note>
        </PanelSectionRow>
      );
  }

  const v2 = settings.mode === "v2";
  const setMaster = (enabled: boolean) => {
    if (v2) void runtime.save({ ...settings, enabled });
    else setClassicMaster(enabled);
  };
  const changeMode = (to: HudSettings["mode"]) => {
    if (switching) return;
    setSwitching(to);
    void switchHudMode(to, {
      overlay: steamOverlay,
      settings,
      classicEnabled: classicEnabled ?? settings.enabled,
      setClassicEnabled: hud.setEnabled,
      save: (next) => runtime.save(next),
    }).finally(() => {
      steam.setSteamMasterEnabled(steamOverlay.diagnostics().master_enabled);
      setSwitching(null);
    });
  };
  const shownMode = switching ?? settings.mode;
  return (
    <>
      <PanelSectionRow>
        <ToggleField
          label={t("hud.show")}
          checked={v2 ? settings.enabled : classicEnabled === true}
          disabled={v2 ? !settings.enabled && !canDrawOverGames() : classicEnabled === undefined}
          onChange={setMaster}
          bottomSeparator="none"
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField
          label={t("hud2.switch")}
          description={t("hud2.switch.desc")}
          checked={shownMode === "v2"}
          disabled={switching !== null}
          onChange={(on) => changeMode(on ? "v2" : "classic")}
        />
      </PanelSectionRow>
      {v2
        ? <HudV2Block runtime={runtime} onUseClassic={() => changeMode("classic")} />
        : <ClassicHudSection hud={hud} steam={steam} />}
      <PanelSectionRow style={v2 ? { paddingTop: theme.space.sm } : undefined}>
        <OutlineAction onPress={() => openReportModal(["hud"])} label={t("hud2.report")} icon={<LuFlag aria-hidden />} />
      </PanelSectionRow>
      {v2 && <HudShortcutRow runtime={runtime} shortcut={settings.shortcut} />}
    </>
  );
};
