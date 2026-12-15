import { Focusable, GamepadButton, GamepadEvent, NavEntryPositionPreferences, TextField } from "@decky/ui";
import { FC, ReactNode, useEffect, useRef, useState } from "react";
import {
  LuAlignCenter, LuAlignLeft, LuAlignRight, LuArrowDownToLine, LuArrowUpToLine, LuCalendarDays, LuCamera,
  LuChartColumn, LuChevronLeft, LuChevronRight, LuClock3, LuCloudSun, LuCopy, LuFrame, LuGamepad2,
  LuItalic, LuLayoutGrid, LuMinus, LuMove, LuRedo2, LuSave, LuScaling, LuSend, LuSparkles, LuSprout,
  LuTrash2, LuTrophy, LuType, LuUndo2, LuUsers,
} from "react-icons/lu";

import { saveEInkDesign, setEInkPrefs, type EInkBlock, type EInkDesign, type EInkPrefs } from "../../api";
import {
  ActionButton, Chip, ChipRow, EditorShell, IconButton, InspectorGroup, Segmented, useEditHistory,
  useEditorControls, useLive,
} from "../../components/editor";
import { useI18n } from "../../i18n";
import { focusControl } from "../../navigation/refocusWhenRemoved";
import { theme } from "../../theme";
import { DIRECTIONS } from "../DrawEditor";
import { COLUMNS, MAX_BLOCKS, moveBlock, reorder, resizeBlock, ROWS } from "./designGrid";
import { CATEGORIES, CATEGORY_BLOCKS, forgetEInkDesigns, newBlock, type BlockCategory, type BlockType } from "./designs";
import { renderScreen, repaintEInk, showOnPanel } from "./engine";
import { EINK_HEIGHT, EINK_WIDTH } from "./frame";
import { InkPreview } from "./InkPreview";

// The panel draws a whole page from scratch, so the preview waits for the user to stop moving.
const PREVIEW_MS = 150;
const CATEGORIES_PER_ROW = 3;
const PIECES_PER_ROW = 2;
// The page is drawn once at panel size and scaled by CSS, so the stage needs no whole scale of its own.
const FIT = { width: EINK_WIDTH, height: EINK_HEIGHT, min: 1, max: 1, initial: 1 };

const ICONS: Record<BlockType, ReactNode> = {
  text: <LuType />, clock: <LuClock3 />, date: <LuCalendarDays />, weather: <LuCloudSun />, cover: <LuGamepad2 />,
  title: <LuType />, stats: <LuTrophy />, photo: <LuCamera />, bonsai: <LuSprout />, friends: <LuUsers />,
  fortnight: <LuChartColumn />, forgotten: <LuSparkles />, line: <LuMinus />, frame: <LuFrame />,
};

const chunk = <T,>(list: readonly T[], size: number): T[][] =>
  Array.from({ length: Math.ceil(list.length / size) }, (_, i) => list.slice(i * size, i * size + size));

interface Draft {
  name: string;
  blocks: EInkBlock[];
}

export const DesignBody: FC<{ initial: EInkDesign; prefs: EInkPrefs; onSaved: (id: string) => void }> = ({ initial, prefs, onSaved }) => {
  const { t } = useI18n();
  const { close, leave, markDirty } = useEditorControls();
  const history = useEditHistory<Draft>({ name: initial.name, blocks: initial.blocks });
  const { name, blocks } = history.present;
  // The id lives outside the history: undoing an edit must not forget where the design is kept.
  const [id, setId] = useState(initial.id);
  const [selected, setSelected] = useState(0);
  const [picked, setPicked] = useState(false);
  const [sizing, setSizing] = useState(false);
  const [tab, setTab] = useState<"pieces" | "edit">(initial.blocks.length ? "edit" : "pieces");
  const [category, setCategory] = useState<BlockCategory>("text");
  const [bits, setBits] = useState<Uint8Array | null>(null);
  const [busy, setBusy] = useState(false);
  const [warning, setWarning] = useState<string | null>(null);
  const stage = useRef<HTMLDivElement>(null);
  const tabs = useRef<HTMLDivElement>(null);
  const current = blocks[selected];

  useEffect(() => {
    let live = true;
    const timer = window.setTimeout(() => {
      void renderScreen("composer", prefs, Date.now(), 1, { id, name, blocks })
        .then((page) => { if (live) setBits(page.bits); })
        .catch(() => undefined);
    }, PREVIEW_MS);
    return () => { live = false; window.clearTimeout(timer); };
  }, [JSON.stringify(blocks)]);

  const edit = (next: Draft) => {
    markDirty();
    setWarning(null);
    history.push(next);
  };
  const update = (patch: Partial<EInkBlock>) => {
    if (current) edit({ name, blocks: blocks.map((block, i) => (i === selected ? { ...block, ...patch } : block)) });
  };
  const focusTabs = () => focusControl(tabs.current?.querySelector<HTMLElement>(".Focusable, .DialogButton, button") ?? tabs.current);

  const add = (type: BlockType) => {
    if (blocks.length >= MAX_BLOCKS) return setWarning(t("eink.design.full", { n: MAX_BLOCKS }));
    edit({ name, blocks: [...blocks, newBlock(type, blocks, t("eink.design.sample"))] });
    setSelected(blocks.length);
    // The new piece arrives held on the page, ready for the d-pad.
    hold(true);
    setSizing(false);
    setTab("edit");
    focusControl(stage.current);
  };
  const remove = () => {
    if (!current) return;
    const left = blocks.filter((_, i) => i !== selected);
    // The chips of the Edit tab go away with the last piece: the focus has to leave first.
    if (!left.length) focusTabs();
    edit({ name, blocks: left });
    setSelected(Math.max(0, Math.min(selected, left.length - 1)));
    setPicked(false);
    if (!left.length) setTab("pieces");
  };
  const duplicate = () => {
    if (!current) return;
    if (blocks.length >= MAX_BLOCKS) return setWarning(t("eink.design.full", { n: MAX_BLOCKS }));
    edit({ name, blocks: [...blocks, moveBlock(current, 1, 1)] });
    setSelected(blocks.length);
  };
  const layer = (step: number) => {
    const moved = reorder(blocks, selected, step);
    if (moved.index === selected) return;
    edit({ name, blocks: moved.blocks });
    setSelected(moved.index);
  };
  const pick = (step: number) => {
    if (blocks.length < 2) return;
    setSelected((selected + step + blocks.length) % blocks.length);
    setTab("edit");
  };

  const saving = useRef(false);
  const save = async (): Promise<string | null> => {
    // Two presses in the same tick would make two designs out of one.
    if (saving.current) return null;
    saving.current = true;
    setBusy(true);
    try {
      const result = await saveEInkDesign({ id, name, blocks });
      if (!result?.ok) {
        setWarning(t("eink.design.saveFailed"));
        return null;
      }
      setId(result.id);
      forgetEInkDesigns();
      // The design on the panel just changed under the engine's feet: it has to draw it again.
      repaintEInk();
      markDirty(false);
      onSaved(result.id);
      return result.id;
    } catch {
      setWarning(t("eink.design.saveFailed"));
      return null;
    } finally {
      saving.current = false;
      setBusy(false);
    }
  };
  const sent = useRef(false);
  const show = async () => {
    if (sent.current) return;
    const saved = await save();
    if (saved === null) return;
    sent.current = true;
    const chosen: EInkPrefs = { ...prefs, mode: "composer", design: saved };
    await setEInkPrefs({ mode: "composer", design: saved }).catch(() => undefined);
    await showOnPanel("composer", chosen, "user", { id: saved, name, blocks }).catch(() => undefined);
    close();
  };

  const move = (event: GamepadEvent) => {
    const delta = DIRECTIONS[event.detail.button];
    if (!picked || !delta || !current) return;
    event.preventDefault();
    event.stopPropagation();
    edit({ name, blocks: blocks.map((block, i) => (i === selected
      ? (sizing ? resizeBlock(block, delta[0], delta[1]) : moveBlock(block, delta[0], delta[1]))
      : block)) });
  };
  const bumper = (event: GamepadEvent) => {
    const button = event.detail.button;
    if (button !== GamepadButton.BUMPER_LEFT && button !== GamepadButton.BUMPER_RIGHT) return;
    event.preventDefault();
    event.stopPropagation();
    pick(button === GamepadButton.BUMPER_RIGHT ? 1 : -1);
  };
  const hold = (on: boolean) => {
    // A whole drag is one undo step: holding opens the transaction, dropping closes it.
    if (on) history.begin();
    else history.commit();
    setPicked(on);
  };

  const pad = {
    toggle: useLive(() => { if (current) hold(!picked); }),
    move: useLive(move),
    bumper: useLive(bumper),
    drop: useLive((event: GamepadEvent) => { event.preventDefault(); event.stopPropagation(); hold(false); }),
    mode: useLive((event: GamepadEvent) => { event.preventDefault(); event.stopPropagation(); setSizing(!sizing); }),
    blur: useLive(() => { if (picked) hold(false); }),
  };

  const renderStage = () => {
    // The page is shown at its own size when it fits and shrinks with the window; the frame around the
    // chosen piece is placed in shares of the page, so it follows whatever size the stage ends up at.
    const share = current ? { left: `${(current.x / COLUMNS) * 100}%`, top: `${(current.y / ROWS) * 100}%`,
      width: `${(current.w / COLUMNS) * 100}%`, height: `${(current.h / ROWS) * 100}%` } : null;
    return (
      <Focusable ref={stage} data-pdc-editor-canvas onActivate={pad.toggle} onClick={pad.toggle}
        onGamepadDirection={picked ? pad.move : undefined} onButtonDown={picked ? pad.bumper : undefined}
        onGamepadBlur={pad.blur}
        onSecondaryButton={picked ? pad.mode : undefined}
        onSecondaryActionDescription={picked ? t(sizing ? "eink.design.toMove" : "eink.design.toSize") : undefined}
        onCancelButton={picked ? pad.drop : undefined} onCancelActionDescription={picked ? t("eink.design.drop") : undefined}
        onOKActionDescription={t(picked ? "eink.design.drop" : "eink.design.grab")}
        style={{ position: "relative", width: EINK_WIDTH, maxWidth: "100%", maxHeight: "100%",
          aspectRatio: `${EINK_WIDTH} / ${EINK_HEIGHT}`, flex: "0 1 auto", borderRadius: theme.radius.sm }}>
        <InkPreview bits={bits} label={t("eink.design.preview")} width={EINK_WIDTH} height={EINK_HEIGHT}
          style={{ padding: 0, width: "100%", height: "100%", boxShadow: "none", borderRadius: theme.radius.sm }} />
        {share && (
          <div style={{ position: "absolute", ...share,
            boxSizing: "border-box", pointerEvents: "none", borderRadius: theme.radius.sm,
            border: `2px ${picked ? "solid" : "dashed"} ${picked ? theme.color.accent : theme.color.textPrimary}`,
            boxShadow: picked ? `0 0 18px rgba(${theme.color.accentRgb},0.65)` : "none",
            transition: "left 70ms ease, top 70ms ease, width 90ms ease, height 90ms ease" }} />
        )}
      </Focusable>
    );
  };

  const blockLabel = (block: EInkBlock) =>
    (block.type === "text" ? block.text?.trim() : "") || t(`eink.design.block.${block.type}`);

  const footer = (
    <div style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
      <Focusable flow-children="row" style={{ display: "flex", alignItems: "center", gap: theme.space.xs, justifyContent: "center" }}>
        <IconButton label={t("eink.design.prev")} onPress={() => pick(-1)} disabled={blocks.length < 2}><LuChevronLeft /></IconButton>
        <span style={{ display: "flex", alignItems: "center", gap: theme.space.sm, minWidth: 0, maxWidth: 260, fontSize: theme.ev.fontBody,
          fontWeight: 700, color: theme.ev.text }}>
          {current ? ICONS[current.type] : <LuLayoutGrid />}
          <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {current ? blockLabel(current) : t("eink.design.empty")}
          </span>
          {current && <span style={{ color: theme.ev.textMuted, fontWeight: 600, whiteSpace: "nowrap" }}>
            {t("eink.design.pieceOf", { n: selected + 1, total: blocks.length })}
          </span>}
        </span>
        <IconButton label={t("eink.design.next")} onPress={() => pick(1)} disabled={blocks.length < 2}><LuChevronRight /></IconButton>
        <IconButton label={t("eink.design.undo")} onPress={history.undo} disabled={!history.canUndo}><LuUndo2 /></IconButton>
        <IconButton label={t("eink.design.redo")} onPress={history.redo} disabled={!history.canRedo}><LuRedo2 /></IconButton>
        <ActionButton label={t("eink.design.save")} icon={<LuSave />} onPress={() => void save()} disabled={busy} />
      </Focusable>
      <span style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: theme.space.xs, fontSize: theme.ev.fontCaption,
        color: picked ? theme.ev.accent : theme.ev.textMuted, fontWeight: 650 }}>
        {picked && sizing ? <LuScaling /> : <LuMove />}
        {t(picked ? (sizing ? "eink.design.sizing" : "eink.design.moving") : "eink.design.move")}
      </span>
    </div>
  );

  const piecesPanel = (
    <>
      <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
        {chunk(CATEGORIES, CATEGORIES_PER_ROW).map((row, r) => (
          <ChipRow key={r}>
            {row.map((value) => (
              <Chip key={value} active={category === value} label={t(`eink.design.cat.${value}`)} onPick={() => setCategory(value)} />
            ))}
            {row.length < CATEGORIES_PER_ROW && <div style={{ flex: CATEGORIES_PER_ROW - row.length }} />}
          </ChipRow>
        ))}
      </Focusable>
      <Focusable flow-children="column" style={{ display: "flex", flexDirection: "column", gap: theme.space.xs }}>
        {chunk(CATEGORY_BLOCKS[category], PIECES_PER_ROW).map((row, r) => (
          <ChipRow key={r}>
            {row.map((type) => (
              <Chip key={type} active={false} icon={ICONS[type]} label={t(`eink.design.block.${type}`)} onPick={() => add(type)} />
            ))}
            {row.length < PIECES_PER_ROW && <div style={{ flex: PIECES_PER_ROW - row.length }} />}
          </ChipRow>
        ))}
      </Focusable>
    </>
  );

  const options = current && (() => {
    if (current.type === "text") {
      return (
        <InspectorGroup label={t("eink.design.lookText")}>
          <TextField value={current.text ?? ""} onChange={(event) => update({ text: event.target.value.slice(0, 120) })} />
          <Segmented options={(["serif", "display", "sans"] as const).map((value) => ({ value, label: t(`eink.design.font.${value}`) }))}
            value={current.font ?? "serif"} onChange={(value) => update({ font: value })} />
          <Segmented options={(["s", "m", "l", "xl", "fit"] as const).map((value) => ({ value, label: t(`eink.design.size.${value}`) }))}
            value={current.size ?? "m"} onChange={(value) => update({ size: value })} />
          <Segmented options={[
            { value: "left" as const, label: <LuAlignLeft />, ariaLabel: t("eink.design.align.left") },
            { value: "center" as const, label: <LuAlignCenter />, ariaLabel: t("eink.design.align.center") },
            { value: "right" as const, label: <LuAlignRight />, ariaLabel: t("eink.design.align.right") },
          ]} value={current.align ?? "left"} onChange={(value) => update({ align: value })} />
          {(current.font ?? "serif") === "serif" && (
            <ChipRow>
              <Chip active={current.italic === true} pressed={current.italic === true} icon={<LuItalic />}
                label={t("eink.design.italic")} onPick={() => update({ italic: !current.italic })} />
            </ChipRow>
          )}
        </InspectorGroup>
      );
    }
    if (current.type === "date") {
      return (
        <InspectorGroup label={t("eink.design.dateFormat")}>
          <Segmented options={(["long", "short"] as const).map((value) => ({ value, label: t(`eink.design.format.${value}`) }))}
            value={current.format ?? "long"} onChange={(value) => update({ format: value })} />
        </InspectorGroup>
      );
    }
    if (current.type === "photo") {
      return (
        <InspectorGroup label={t("eink.design.photoSource")}>
          <Segmented options={(["last", "rotate"] as const).map((value) => ({ value, label: t(`eink.design.source.${value}`) }))}
            value={current.source ?? "last"} onChange={(value) => update({ source: value })} />
        </InspectorGroup>
      );
    }
    return null;
  })();

  const editPanel = current ? (
    <>
      <InspectorGroup label={t("eink.design.place")}>
        <ChipRow>
          <Chip active={picked && !sizing} pressed={picked && !sizing} icon={<LuMove />} label={t("eink.design.move")}
            onPick={() => { setSizing(false); if (!picked) hold(true); focusControl(stage.current); }} />
          <Chip active={picked && sizing} pressed={picked && sizing} icon={<LuScaling />} label={t("eink.design.size")}
            onPick={() => { setSizing(true); if (!picked) hold(true); focusControl(stage.current); }} />
        </ChipRow>
        <ChipRow>
          <Chip active={false} icon={<LuArrowUpToLine />} label={t("eink.design.forward")} onPick={() => layer(1)} />
          <Chip active={false} icon={<LuArrowDownToLine />} label={t("eink.design.backward")} onPick={() => layer(-1)} />
        </ChipRow>
        <ChipRow>
          <Chip active={false} icon={<LuCopy />} label={t("eink.design.duplicate")} onPick={duplicate} />
          <Chip active={false} icon={<LuTrash2 />} label={t("eink.design.remove")} onPick={remove} />
        </ChipRow>
      </InspectorGroup>
      {options}
    </>
  ) : (
    <span style={{ fontSize: theme.ev.fontCaption, color: theme.ev.textMuted }}>{t("eink.design.empty")}</span>
  );

  const inspector = (
    <>
      <Focusable ref={tabs} flow-children="row" navEntryPreferPosition={NavEntryPositionPreferences.MAINTAIN_X}
        style={{ display: "flex", gap: theme.space.xs }}>
        {(["pieces", "edit"] as const).map((value) => (
          <Chip key={value} active={tab === value} label={t(`eink.design.tab.${value}`)} onPick={() => setTab(value)} />
        ))}
      </Focusable>
      {tab === "pieces" ? piecesPanel : editPanel}
      <InspectorGroup label={t("eink.design.name")}>
        <TextField value={name} onChange={(event) => { markDirty(); history.replace({ name: event.target.value.slice(0, 40), blocks }); }} />
      </InspectorGroup>
    </>
  );

  return (
    <EditorShell icon={<LuLayoutGrid size={22} />} title={t("eink.design.title")} subtitle="JSAUX E-INK" fit={FIT}
      stage={renderStage} stageFooter={footer} inspector={inspector} backLabel={t("accessories.editor.back")}
      primaryLabel={t("eink.ui.show")} primaryIcon={<LuSend />} primaryBusy={busy} onPrimary={() => void show()}
      onClose={leave} notice={warning} />
  );
};
