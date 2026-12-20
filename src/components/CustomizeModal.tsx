import { FC, Fragment, ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { ModalRoot, Focusable, ButtonItem } from "@decky/ui";
import { showModal } from "../navigation/showModal";
import { LuChevronUp, LuChevronDown, LuEye, LuEyeOff, LuPower, LuPencil, LuCheck, LuBrain, LuPlus, LuSparkles } from "react-icons/lu";

import { useI18n } from "../i18n";
import { theme } from "../theme";
import { TABS, customizationBlocks, blockAvailableOnDevice, powerMonitorOnlyOnDevice, blockOrder, subitemsFor, PINNED_TAB, CATEGORY_IDS } from "../customize/manifest";
import { iconBtn, IconAction } from "./IconAction";
import { orderIds, move, toggle, ensure, Layout } from "../customize/layout";
import { useLayout, saveLayout, resetLayout } from "../customize/store";
import { resetHomeMode, updateShowHome } from "../customize/homePreference";
import { useModules, setModuleDisabled, resetModules } from "../customize/modules";
import { setTdpControlFromSettings } from "../tdp/setTdpControlFromSettings";
import { moduleState, isDisableableSection, sectionModuleDisabled } from "../customize/moduleLogic";
import { FocusRoot } from "./FocusRoot";
import { ACCENTS, DEFAULT_ACCENT, THEME_ACCENT_ID, themeAccentHex } from "../system/accentColor";
import { useAccent, setAccent } from "../system/useAccent";
import { getBatteryState } from "../api";
import { sectionHiddenOnDevice, allBlocksHidden } from "../sections/availability";
import { getPresent, usePresentVersion } from "../customize/present";
import { useViews, createView } from "../customize/viewStore";
import { viewTabId, isViewTabId } from "../customize/views";
import { viewIconNode } from "../customize/viewIcons";
import { openViewEditorModal } from "./ViewEditor";
import { openDisableModuleModal } from "./DisableModuleModal";
import { useDesktopState } from "../desktop/useDesktop";
import { HomeVisibilitySetting } from "./HomeVisibilitySetting";
import { useDevice } from "../system/useDevice";
import { useCustomizeFocusVisibility } from "./useCustomizeFocusVisibility";

// Blocks that are actually backend MODULES (get the on/off power control) rather
// than cosmetic cards (which get the show/hide eye). Everything else is cosmetic.
const BLOCK_MODULE: Record<string, string> = { autoTdp: "autoTdp", curve: "fanControl" };

const iconSquare = (on: boolean): React.CSSProperties => ({
  width: 30, height: 30, borderRadius: theme.shape.inset, display: "flex", alignItems: "center", justifyContent: "center",
  background: on ? `rgba(${theme.color.accentRgb},0.14)` : "rgba(255,255,255,0.06)",
  color: on ? theme.color.accent : theme.color.textMuted,
});

const viewTag: React.CSSProperties = {
  flexShrink: 0, fontSize: `var(--pdc-modal-caption, ${theme.font.caption}px)`, color: theme.color.accent,
  background: `rgba(${theme.color.accentRgb},0.14)`,
  padding: "1px 7px", borderRadius: theme.shape.chip, whiteSpace: "nowrap",
};

/** A row inside an expanded category. Everything can be hidden (eye); rows with
 *  backend machinery (Auto‑TDP, fan control) additionally get an on/off power.
 *  The power column stays reserved (empty) on eye-only rows so they align. */
const ExpansionRow: FC<{
  label: string; icon: ReactNode; indent?: number;
  hidden: boolean; onToggleHide: () => void;
  off?: boolean; onToggleOff?: () => void;
}> = ({ label, icon, indent = 0, hidden, onToggleHide, off, onToggleOff }) => {
  const { t } = useI18n();
  return (
    <Focusable flow-children="row" style={{ display: "flex", alignItems: "center", gap: theme.space.sm, paddingLeft: theme.space.sm + indent, opacity: off || hidden ? 0.55 : 1 }}>
      <span style={{ display: "flex", color: theme.color.textMuted }}>{icon}</span>
      <span style={{ flex: 1, minWidth: 0, fontSize: `var(--pdc-modal-body, ${theme.font.body}px)`, color: theme.color.textPrimary, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{label}</span>
      <IconAction label={hidden ? t("customize.show") : t("customize.hide")} color={theme.color.textMuted} onTap={onToggleHide}>
        {hidden ? <LuEyeOff size={17} /> : <LuEye size={17} />}
      </IconAction>
      {onToggleOff ? (
        <IconAction label={off ? t("customize.enable") : t("customize.disable")} color={off ? theme.color.textMuted : theme.color.accent} onTap={onToggleOff}>
          <LuPower size={17} />
        </IconAction>
      ) : (
        <span style={{ width: 30 }} />
      )}
    </Focusable>
  );
};

const AccentSwatch: FC<{ id: string; hex: string; on: boolean; label: string; children?: ReactNode }> = ({ id, hex, on, label, children }) => (
  <Focusable
    aria-label={label}
    data-pdc-modal-swatch
    onActivate={() => setAccent(id)}
    onClick={() => setAccent(id)}
    style={{
      width: 26, height: 26, borderRadius: 999, background: hex,
      ["--pdc-modal-swatch-color" as string]: hex,
      display: "flex", alignItems: "center", justifyContent: "center", cursor: "pointer",
      boxShadow: on ? `0 0 0 2px ${theme.color.surface}, 0 0 0 4px ${hex}` : `inset 0 0 0 1px ${theme.color.hairline}`,
    }}
  >
    {on ? <LuCheck size={15} color="#fff" /> : children}
  </Focusable>
);

const AccentPicker: FC = () => {
  const { t } = useI18n();
  const active = useAccent();
  const followed = themeAccentHex() ?? DEFAULT_ACCENT.hex;
  return (
    <div style={{ ...theme.card, padding: theme.space.md, display: "flex", flexDirection: "column", gap: theme.space.sm }}>
      <span style={{ fontSize: `var(--pdc-modal-body, ${theme.font.body}px)`, color: theme.color.textPrimary }}>{t("customize.accent")}</span>
      <Focusable flow-children="grid" style={{ display: "flex", flexWrap: "wrap", gap: theme.space.sm }}>
        <AccentSwatch id={THEME_ACCENT_ID} hex={followed} on={active.id === THEME_ACCENT_ID} label={t("accent.default")}>
          <LuSparkles size={13} color="#fff" />
        </AccentSwatch>
        {ACCENTS.map((a) => (
          <AccentSwatch key={a.id} id={a.id} hex={a.hex} on={a.id === active.id} label={t(`accent.${a.id}`)} />
        ))}
      </Focusable>
      <span style={{ fontSize: `var(--pdc-modal-caption, ${theme.font.caption}px)`, color: theme.color.textMuted }}>{t("customize.accentHint")}</span>
    </div>
  );
};

const CustomizeBody: FC = () => {
  const focusVisibilityRef = useCustomizeFocusVisibility();
  const { t } = useI18n();
  const layout = useLayout();
  const disabled = useModules();
  const desktopMode = !!useDesktopState().state?.enabled;
  useAccent(); // re-render the whole modal live when the accent changes (separate root)
  usePresentVersion();
  const [editing, setEditing] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  // Device (one-time) so we don't list a category this machine can't use (e.g.
  // Mandos on the Steam Deck) — mirrors the shell's tab gating.
  const device = useDevice();
  const powerMonitorOnly = powerMonitorOnlyOnDevice(device);
  const [chargeLimitSupported, setChargeLimitSupported] = useState(false);
  useEffect(() => {
    let alive = true;
    getBatteryState()
      .then(({ charge_limit }) => {
        if (alive) setChargeLimitSupported(charge_limit.supported);
      })
      .catch(() => {
        if (alive) setChargeLimitSupported(false);
      });
    return () => { alive = false; };
  }, []);

  const views = useViews();
  const viewOf = (tabId: string) => views.find((v) => viewTabId(v.id) === tabId);
  const tabOrder = orderIds([...CATEGORY_IDS, ...views.map((v) => viewTabId(v.id))], layout.tabs.order)
    .filter((id) => isViewTabId(id) || (CATEGORY_IDS.includes(id) && !sectionHiddenOnDevice(device, id)));
  const tabHidden = (id: string) => (layout.tabs.hidden ?? []).includes(id);

  const save = (next: Layout) => saveLayout(next);
  const setTabHidden = (id: string) =>
    save({ ...layout, tabs: { order: layout.tabs.order ?? [], hidden: toggle(layout.tabs.hidden ?? [], id) } });
  // Show a category again: clear its own hide AND un-hide all its children (a tab
  // hidden only because every child was hidden comes back when we restore them).
  const showCategory = (id: string) => {
    const pref = layout.blocks[id] ?? { order: [], hidden: [] };
    save({
      ...layout,
      tabs: { order: layout.tabs.order ?? [], hidden: (layout.tabs.hidden ?? []).filter((x) => x !== id) },
      blocks: { ...layout.blocks, [id]: { ...pref, hidden: [] } },
    });
  };
  const moveTab = (id: string, dir: -1 | 1) => {
    const next = move(tabOrder, id, dir);
    save({ ...layout, tabs: { ...layout.tabs, order: [...next, PINNED_TAB] } });
  };
  const setBlockHidden = (cat: string, block: string) => {
    const pref = layout.blocks[cat] ?? { order: [], hidden: [] };
    save({ ...layout, blocks: { ...layout.blocks, [cat]: { ...pref, hidden: toggle(pref.hidden ?? [], block) } } });
  };
  const setSubitemHidden = (block: string, sub: string) =>
    save({ ...layout, subitems: { ...layout.subitems, [block]: toggle(layout.subitems[block] ?? [], sub) } });
  // Idempotent hide for the disable modal's hide-instead (never un-hides).
  const hideTab = (id: string) =>
    save({ ...layout, tabs: { order: layout.tabs.order ?? [], hidden: ensure(layout.tabs.hidden ?? [], id) } });
  const hideBlock = (cat: string, block: string) => {
    const pref = layout.blocks[cat] ?? { order: [], hidden: [] };
    save({ ...layout, blocks: { ...layout.blocks, [cat]: { ...pref, hidden: ensure(pref.hidden ?? [], block) } } });
  };
  const hideSubitem = (block: string, sub: string) =>
    save({ ...layout, subitems: { ...layout.subitems, [block]: ensure(layout.subitems[block] ?? [], sub) } });

  const catMeta = (id: string) => TABS.find((x) => x.id === id)!;
  const learningDependencies = powerMonitorOnly ? new Set(disabled).add("power") : disabled;
  const learningState = moduleState("learning", learningDependencies, false, false);

  // Enabling is immediate; disabling is global → confirm first.
  const toggleModule = (id: string, name: string, off: boolean, onHideInstead?: () => void) => {
    if (off) {
      if (id === "power") void setTdpControlFromSettings(true, t);
      else void setModuleDisabled(id, false);
      return;
    }
    openDisableModuleModal({
      moduleName: name,
      body: id === "chargeLimit" ? t("customize.disable.chargeLimit.body") : undefined,
      onDisable: () => setModuleDisabled(id, true),
      onHideInstead,
    });
  };
  // Create once per press (Focusable can fire both onActivate and onClick).
  const creating = useRef(false);
  const onNewView = useCallback(() => {
    if (creating.current) return;
    creating.current = true;
    setTimeout(() => { creating.current = false; }, 0);
    openViewEditorModal(createView(""));
  }, []);

  return (
    <div ref={focusVisibilityRef} style={{ display: "flex", flexDirection: "column", gap: theme.space.md, padding: theme.space.sm, maxWidth: 640, width: "100%", margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ fontSize: `var(--pdc-modal-title, ${theme.font.value}px)`, color: theme.color.textPrimary }}>{t("customize.title")}</div>
        <Focusable
          noFocusRing
          style={{
            ...iconBtn, gap: theme.space.xs, padding: `${theme.space.xs}px ${theme.space.sm}px`,
            fontSize: `var(--pdc-modal-caption, ${theme.font.caption}px)`,
            color: editing ? theme.color.accent : theme.color.textMuted,
            boxShadow: `inset 0 0 0 1px ${editing ? theme.color.accent : theme.color.hairline}`,
            background: editing ? `rgba(${theme.color.accentRgb},0.14)` : "transparent",
          }}
          aria-label={t("customize.reorder")}
          onActivate={() => { setEditing((v) => !v); setOpenId(null); }}
          onClick={() => { setEditing((v) => !v); setOpenId(null); }}
        >
          {editing ? <LuCheck size={15} /> : <LuPencil size={15} />}
          <span>{editing ? t("customize.reorder.done") : t("customize.reorder")}</span>
        </Focusable>
      </div>

      <HomeVisibilitySetting
        value={layout.showHome}
        onChange={(showHome) => updateShowHome(layout, showHome)}
        deviceHeaderValue={layout.showDeviceHeader}
        onDeviceHeaderChange={(showDeviceHeader) => save({ ...layout, showDeviceHeader })}
      />

      <div style={{ display: "flex", flexDirection: "column", gap: theme.space.sm }}>
        {tabOrder.map((id, i) => {
          if (isViewTabId(id)) {
            const v = viewOf(id);
            if (!v) return null;
            const hidden = tabHidden(id);
            const name = v.name || t("customize.views.namePlaceholder");
            return (
              <div key={id} style={{ ...theme.card, padding: `${theme.space.sm + 2}px ${theme.space.md}px`, opacity: hidden ? 0.55 : 1 }}>
                <Focusable flow-children="row" style={{ display: "flex", alignItems: "center", gap: theme.space.sm }}>
                  <Focusable
                    style={{ display: "flex", alignItems: "center", gap: theme.space.sm, flex: 1, minWidth: 0, cursor: editing ? "default" : "pointer" }}
                    aria-label={name}
                    onActivate={() => !editing && openViewEditorModal(v.id)}
                    onClick={() => !editing && openViewEditorModal(v.id)}
                  >
                    <span style={iconSquare(!hidden)}>{viewIconNode(v.icon, 16)}</span>
                    <span style={{ flex: 1, minWidth: 0, display: "flex", alignItems: "center", gap: theme.space.xs }}>
                      <span style={{ minWidth: 0, fontSize: `var(--pdc-modal-body, ${theme.font.body}px)`, color: theme.color.textPrimary, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {name}
                      </span>
                      <span style={viewTag}>{t("customize.views.tag")}</span>
                      {hidden && <span style={{ color: theme.color.textMuted, fontSize: `var(--pdc-modal-caption, ${theme.font.caption}px)`, whiteSpace: "nowrap" }}> · {t("customize.state.background")}</span>}
                    </span>
                  </Focusable>
                  {editing ? (
                    <>
                      <IconAction label={t("customize.moveUp")} color={i === 0 ? theme.color.textMuted : theme.color.accent} disabled={i === 0} onTap={() => moveTab(id, -1)}>
                        <LuChevronUp size={18} />
                      </IconAction>
                      <IconAction label={t("customize.moveDown")} color={i === tabOrder.length - 1 ? theme.color.textMuted : theme.color.accent} disabled={i === tabOrder.length - 1} onTap={() => moveTab(id, 1)}>
                        <LuChevronDown size={18} />
                      </IconAction>
                    </>
                  ) : (
                    <>
                      <span style={{ display: "flex", justifyContent: "center", width: 30 }}>
                        <IconAction label={hidden ? t("customize.show") : t("customize.hide")} color={theme.color.textMuted} onTap={() => setTabHidden(id)}>
                          {hidden ? <LuEyeOff size={18} /> : <LuEye size={18} />}
                        </IconAction>
                      </span>
                      <span style={{ display: "flex", justifyContent: "center", width: 30 }} />
                      <IconAction label={name} color={theme.color.textMuted} onTap={() => openViewEditorModal(v.id)}>
                        <LuPencil size={17} />
                      </IconAction>
                    </>
                  )}
                </Focusable>
              </div>
            );
          }
          const meta = catMeta(id);
          const present = getPresent(id);
          const monitorOnlyPower = powerMonitorOnly && id === "power";
          const off = !monitorOnlyPower && sectionModuleDisabled(id, disabled, desktopMode);
          // Only the blocks this machine actually renders (fallback: manifest).
          const blocks = customizationBlocks(id, desktopMode, present)
            .filter((block) => blockAvailableOnDevice(block.id, device));
          const visibleBlockIds = device?.monitor_only_power_fans ? blocks.map((block) => block.id) : present;
          // Effective hidden = the tab won't show: user hid it, or every block it
          // has on this machine is hidden. Reflected on the parent's eye so it
          // doesn't read "visible" while the tab is gone.
          const hidden = !off && (tabHidden(id) || allBlocksHidden(id, layout.blocks, visibleBlockIds, desktopMode));
          const expandable = blocks.length > 0 && !off && !editing;
          const open = openId === id && expandable;
          const stateNote = off ? t("customize.state.disabled") : hidden ? t("customize.state.background") : "";
          return (
            <div key={id} style={{ ...theme.card, padding: `${theme.space.sm + 2}px ${theme.space.md}px`, opacity: off ? 0.5 : 1 }}>
              <Focusable flow-children="row" style={{ display: "flex", alignItems: "center", gap: theme.space.sm }}>
                <Focusable
                  style={{ display: "flex", alignItems: "center", gap: theme.space.sm, flex: 1, minWidth: 0, cursor: expandable ? "pointer" : "default" }}
                  aria-label={meta ? t(meta.labelKey) : id}
                  onActivate={() => expandable && setOpenId(open ? null : id)}
                  onClick={() => expandable && setOpenId(open ? null : id)}
                >
                  <span style={iconSquare(!off)}>{meta?.icon(16)}</span>
                  <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
                    <span style={{ fontSize: `var(--pdc-modal-body, ${theme.font.body}px)`, color: theme.color.textPrimary, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {t(meta.labelKey)}
                      {stateNote && <span style={{ color: theme.color.textMuted, fontSize: `var(--pdc-modal-caption, ${theme.font.caption}px)` }}> · {stateNote}</span>}
                    </span>
                  </span>
                </Focusable>

                {editing ? (
                  <>
                    <IconAction label={t("customize.moveUp")} color={i === 0 ? theme.color.textMuted : theme.color.accent} disabled={i === 0} onTap={() => moveTab(id, -1)}>
                      <LuChevronUp size={18} />
                    </IconAction>
                    <IconAction label={t("customize.moveDown")} color={i === tabOrder.length - 1 ? theme.color.textMuted : theme.color.accent} disabled={i === tabOrder.length - 1} onTap={() => moveTab(id, 1)}>
                      <LuChevronDown size={18} />
                    </IconAction>
                  </>
                ) : (
                  <>
                    {/* Fixed eye slot: empty when off (nothing to hide) so the power
                        column stays aligned with enabled rows. */}
                    <span style={{ display: "flex", justifyContent: "center", width: 30 }}>
                      {!off && (
                        <IconAction label={hidden ? t("customize.show") : t("customize.hide")} color={theme.color.textMuted} onTap={() => (hidden ? showCategory(id) : setTabHidden(id))}>
                          {hidden ? <LuEyeOff size={18} /> : <LuEye size={18} />}
                        </IconAction>
                      )}
                    </span>
                    {!monitorOnlyPower && isDisableableSection(id, desktopMode) ? (
                      <IconAction label={off ? t("customize.enable") : t("customize.disable")} color={off ? theme.color.textMuted : theme.color.accent} onTap={() => toggleModule(id, t(meta.labelKey), off, () => hideTab(id))}>
                        <LuPower size={18} />
                      </IconAction>
                    ) : (
                      <span style={{ display: "flex", justifyContent: "center", width: 30 }} />
                    )}
                    {/* Fixed chevron slot so eye/power stay aligned across rows. When
                        expandable it's tappable too (the chevron looks like a button). */}
                    {expandable ? (
                      <IconAction label={t(meta.labelKey)} color={theme.color.textMuted} onTap={() => setOpenId(open ? null : id)}>
                        {open ? <LuChevronUp size={17} /> : <LuChevronDown size={17} />}
                      </IconAction>
                    ) : (
                      <span style={{ display: "flex", justifyContent: "center", width: 30 }} />
                    )}
                  </>
                )}
              </Focusable>

              {open && (
                <div style={{ marginTop: theme.space.sm, paddingTop: theme.space.sm, borderTop: `1px solid ${theme.color.hairline}`, display: "flex", flexDirection: "column", gap: theme.space.sm }}>
                  {orderIds(blockOrder(id, desktopMode), layout.blocks[id]?.order).map((bid) => {
                    const b = blocks.find((x) => x.id === bid);
                    if (!b) return null;
                    const modId = BLOCK_MODULE[bid];
                    const bHidden = (layout.blocks[id]?.hidden ?? []).includes(bid);
                    const mOff = modId ? moduleState(modId, disabled, false, false) === "disabled" : undefined;
                    return (
                      <Fragment key={bid}>
                        <ExpansionRow
                          label={t(b.labelKey)}
                          icon={b.icon}
                          hidden={bHidden}
                          onToggleHide={() => setBlockHidden(id, bid)}
                          off={mOff}
                          onToggleOff={modId ? () => toggleModule(modId, t(b.labelKey), !!mOff, () => hideBlock(id, bid)) : undefined}
                        />
                        {subitemsFor(bid, chargeLimitSupported).map((subitem) => {
                          const moduleId = subitem.moduleId;
                          const off = moduleId
                            ? moduleState(moduleId, disabled, false, false) === "disabled"
                            : undefined;
                          return (
                            <ExpansionRow
                              key={subitem.id}
                              label={t(subitem.labelKey)}
                              icon={subitem.icon}
                              indent={theme.space.lg}
                              hidden={(layout.subitems[bid] ?? []).includes(subitem.id)}
                              onToggleHide={() => setSubitemHidden(bid, subitem.id)}
                              off={off}
                              onToggleOff={moduleId
                                ? () => toggleModule(
                                  moduleId,
                                  t(subitem.labelKey),
                                  !!off,
                                  () => hideSubitem(bid, subitem.id),
                                )
                                : undefined}
                            />
                          );
                        })}
                      </Fragment>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}

        {/* Learning is a global module (no category) — a plain on/off row. */}
        {!editing && (
          <div style={{ ...theme.card, padding: `${theme.space.sm + 2}px ${theme.space.md}px`, opacity: learningState === "disabled" || learningState === "blocked" ? 0.5 : 1 }}>
            <div style={{ display: "flex", alignItems: "center", gap: theme.space.sm }}>
              <span style={iconSquare(learningState === "visible")}><LuBrain size={16} /></span>
              <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
                <span style={{ fontSize: `var(--pdc-modal-body, ${theme.font.body}px)`, color: theme.color.textPrimary }}>{t("settings.telemetry")}</span>
                <span style={{ fontSize: `var(--pdc-modal-caption, ${theme.font.caption}px)`, color: theme.color.textMuted }}>
                  {learningState === "blocked" ? t("customize.module.learning.blocked") : t("customize.module.learning.desc")}
                </span>
              </span>
              {/* Empty eye slot so the power lands in the same column as the categories. */}
              <span style={{ width: 30 }} />
              <IconAction
                label={learningState === "disabled" ? t("customize.enable") : t("customize.disable")}
                color={learningState === "visible" ? theme.color.accent : theme.color.textMuted}
                disabled={learningState === "blocked"}
                onTap={() => toggleModule("learning", t("settings.telemetry"), learningState === "disabled")}
              >
                <LuPower size={18} />
              </IconAction>
              <span style={{ width: 30 }} />{/* empty chevron slot */}
            </div>
          </div>
        )}
      </div>

      {!editing && (
        <>
          <div style={theme.sectionLabel}>{t("customize.views.title")}</div>
          <div style={{ ...theme.card, padding: theme.space.md, display: "flex", flexDirection: "column", gap: theme.space.sm }}>
            <span style={{ fontSize: `var(--pdc-modal-caption, ${theme.font.caption}px)`, color: theme.color.textMuted }}>
              {views.length === 0 ? t("customize.views.none") : t("customize.views.reorderHint")}
            </span>
            <Focusable
              style={{ ...iconBtn, gap: theme.space.xs, justifyContent: "center", padding: `${theme.space.sm}px`, color: theme.color.accent, boxShadow: `inset 0 0 0 1px ${theme.color.hairline}` }}
              aria-label={t("customize.views.new")}
              onActivate={onNewView}
              onClick={onNewView}
            >
              <LuPlus size={16} /> <span style={{ fontSize: `var(--pdc-modal-body, ${theme.font.body}px)` }}>{t("customize.views.new")}</span>
            </Focusable>
          </div>

          <div style={theme.sectionLabel}>{t("customize.appearance")}</div>
          <AccentPicker />
          <ButtonItem layout="below" onClick={() => { resetLayout(); resetModules(); resetHomeMode(); }}>
            {t("customize.reset")}
          </ButtonItem>
        </>
      )}
    </div>
  );
};

const CustomizeModal: FC<{ closeModal?: () => void }> = ({ closeModal }) => (
  <ModalRoot closeModal={closeModal} bAllowFullSize>
    <FocusRoot settingsModal="customize">
      <CustomizeBody />
    </FocusRoot>
  </ModalRoot>
);

/** Open the full-screen customization editor. Saves are live (module store),
 *  so the shell/sections update behind the modal with no onClose plumbing. */
export function openCustomizeModal(): void {
  showModal(<CustomizeModal />, window, undefined, "customize");
}
