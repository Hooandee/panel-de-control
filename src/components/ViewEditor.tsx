import { FC, Fragment, useState } from "react";
import { ModalRoot, Focusable, TextField, ButtonItem } from "@decky/ui";
import { RemovableRow } from "../navigation/RemovableRow";
import { showModal } from "../navigation/showModal";
import { LuChevronUp, LuChevronDown, LuPlus, LuX, LuCheck } from "react-icons/lu";

import { useI18n } from "../i18n";
import { theme } from "../theme";
import { FocusRoot } from "./FocusRoot";
import { IconAction } from "./IconAction";
import { IconPickerGrid } from "./IconPickerGrid";
import { TABS, PICKABLE_BLOCKS, pickableBlocksForSection, blockAvailableOnDevice, CATEGORY_IDS } from "../customize/manifest";
import { move } from "../customize/layout";
import { getPresent } from "../customize/present";
import { useViews, renameView, setViewIcon, setViewBlocks, deleteView } from "../customize/viewStore";
import { VIEW_ICON_KEYS, ViewIconKey } from "../customize/views";
import { viewIconNode } from "../customize/viewIcons";
import { useDesktopState } from "../desktop/useDesktop";
import { useDevice } from "../system/useDevice";

const META = new Map(
  Object.values(PICKABLE_BLOCKS).flat().map((b) => [b.id, b] as const),
);

const ViewEditorBody: FC<{ viewId: string; closeModal?: () => void }> = ({ viewId, closeModal }) => {
  const { t } = useI18n();
  const desktopMode = !!useDesktopState().state?.enabled;
  const monitorOnlyPowerFans = useDevice()?.monitor_only_power_fans === true;
  const view = useViews().find((v) => v.id === viewId);
  const [confirmDel, setConfirmDel] = useState(false);
  if (!view) return null;

  const blocks = view.blocks;
  const label = (id: string) => {
    const m = META.get(id);
    return m ? t(m.labelKey) : id;
  };
  const removeBlock = (id: string) => setViewBlocks(viewId, blocks.filter((b) => b !== id));
  const addBlock = (id: string) => setViewBlocks(viewId, [...blocks, id]);
  const moveBlock = (id: string, dir: -1 | 1) => setViewBlocks(viewId, move(blocks, id, dir));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.md, padding: theme.space.sm, maxWidth: 640, width: "100%", margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: theme.space.sm }}>
        <div style={{ fontSize: theme.font.value, color: theme.color.textPrimary }}>{t("customize.views.title")}</div>
        <Focusable
          style={{
            display: "flex", alignItems: "center", justifyContent: "center", gap: theme.space.xs,
            padding: `${theme.space.xs}px ${theme.space.md}px`, borderRadius: theme.radius.sm,
            background: theme.color.accent, color: theme.color.onAccent, fontWeight: 700,
            fontSize: theme.font.body, cursor: "pointer", whiteSpace: "nowrap",
          }}
          aria-label={t("customize.views.done")}
          onActivate={() => closeModal?.()}
          onClick={() => closeModal?.()}
        >
          <LuCheck size={16} /> {t("customize.views.done")}
        </Focusable>
      </div>

      <div style={{ ...theme.card, padding: theme.space.md, display: "flex", flexDirection: "column", gap: theme.space.sm }}>
        <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{t("customize.views.name")}</span>
        <TextField value={view.name} onChange={(e) => renameView(viewId, e.target.value)} bShowClearAction />
        <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted, marginTop: theme.space.xs }}>{t("customize.views.icon")}</span>
        <IconPickerGrid
          keys={VIEW_ICON_KEYS}
          value={view.icon}
          renderIcon={(key, size) => viewIconNode(key as ViewIconKey, size)}
          onPick={(key) => setViewIcon(viewId, key as ViewIconKey)}
        />
      </div>

      <div style={{ ...theme.card, padding: theme.space.md, display: "flex", flexDirection: "column", gap: theme.space.sm }}>
        <span style={{ fontSize: theme.font.body, color: theme.color.textPrimary }}>{t("customize.views.blocks")}</span>
        {blocks.length === 0 ? (
          <span style={{ fontSize: theme.font.caption, color: theme.color.textMuted }}>{t("customize.views.empty")}</span>
        ) : (
          blocks.map((id, i) => (
            <RemovableRow key={id} style={{ display: "flex", alignItems: "center", gap: theme.space.sm }}>
              <span style={{ display: "flex", color: theme.color.textMuted }}>{META.get(id)?.icon}</span>
              <span style={{ flex: 1, minWidth: 0, fontSize: theme.font.body, color: theme.color.textPrimary, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{label(id)}</span>
              <IconAction label={t("customize.moveUp")} color={i === 0 ? theme.color.textMuted : theme.color.accent} disabled={i === 0} onTap={() => moveBlock(id, -1)}><LuChevronUp size={18} /></IconAction>
              <IconAction label={t("customize.moveDown")} color={i === blocks.length - 1 ? theme.color.textMuted : theme.color.accent} disabled={i === blocks.length - 1} onTap={() => moveBlock(id, 1)}><LuChevronDown size={18} /></IconAction>
              <IconAction label={t("customize.hide")} color={theme.color.danger} onTap={() => removeBlock(id)}><LuX size={18} /></IconAction>
            </RemovableRow>
          ))
        )}
      </div>

      <div style={{ ...theme.card, padding: theme.space.md, display: "flex", flexDirection: "column", gap: theme.space.sm }}>
        <span style={{ fontSize: theme.font.body, color: theme.color.textPrimary }}>{t("customize.views.add")}</span>
        {CATEGORY_IDS.map((cat) => {
          const meta = TABS.find((x) => x.id === cat)!;
          const avail = pickableBlocksForSection(cat, desktopMode, getPresent(cat))
            .map((block) => block.id)
            .filter((id) => !blocks.includes(id) && META.has(id) && blockAvailableOnDevice(id, monitorOnlyPowerFans));
          if (avail.length === 0) return null;
          return (
            <Fragment key={cat}>
              <div style={{ display: "flex", alignItems: "center", gap: theme.space.xs, marginTop: theme.space.xs, color: theme.color.textMuted }}>
                {meta.icon(16)}
                <span style={{ fontSize: theme.font.caption }}>{t(meta.labelKey)}</span>
              </div>
              {avail.map((id) => (
                <div key={id} style={{ display: "flex", alignItems: "center", gap: theme.space.sm, paddingLeft: theme.space.md }}>
                  <span style={{ display: "flex", color: theme.color.textMuted }}>{META.get(id)?.icon}</span>
                  <span style={{ flex: 1, minWidth: 0, fontSize: theme.font.body, color: theme.color.textPrimary }}>{label(id)}</span>
                  <IconAction label={t("customize.views.add")} color={theme.color.accent} onTap={() => addBlock(id)}><LuPlus size={18} /></IconAction>
                </div>
              ))}
            </Fragment>
          );
        })}
      </div>

      <ButtonItem
        layout="below"
        onClick={() => {
          if (!confirmDel) { setConfirmDel(true); return; }
          deleteView(viewId);
          closeModal?.();
        }}
      >
        {confirmDel ? t("customize.views.deleteConfirm") : t("customize.views.delete")}
      </ButtonItem>
    </div>
  );
};

const ViewEditorModal: FC<{ viewId: string; closeModal?: () => void }> = ({ viewId, closeModal }) => (
  <ModalRoot closeModal={closeModal} bAllowFullSize>
    <FocusRoot>
      <ViewEditorBody viewId={viewId} closeModal={closeModal} />
    </FocusRoot>
  </ModalRoot>
);

export function openViewEditorModal(viewId: string): void {
  showModal(<ViewEditorModal viewId={viewId} />, window);
}
