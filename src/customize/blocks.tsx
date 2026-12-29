import { FC, useEffect, useMemo } from "react";

import { useLayout } from "./store";
import { visibleIds } from "./layout";
import { blockOrder } from "./manifest";
import { markBlockPresent } from "./present";
import { theme } from "../theme";
import { PowerAwareBlocks } from "../power/PowerAwareBlocks";

// Container-owned spacing between blocks (blocks stay margin-neutral).
export const BLOCK_GAP = theme.space.card;

export interface BlockDef {
  Component: FC;
  sectionId: string;
  useAvailable?: () => boolean;
}

const REGISTRY: Record<string, BlockDef> = {};

export function registerBlock(id: string, def: BlockDef): void {
  REGISTRY[id] = def;
}

export function getBlockDef(id: string): BlockDef | undefined {
  return REGISTRY[id];
}

export const Block: FC<{ id: string }> = ({ id }) => {
  const def = REGISTRY[id];
  if (!def) return null;
  const C = def.Component;
  return <C />;
};

const alwaysAvailable = () => true;

// Reports availability without rendering the block (so the editor lists hidden
// blocks). sectionKey is a section id or `view:<id>`.
export const BlockProbe: FC<{ sectionKey: string; id: string }> = ({ sectionKey, id }) => {
  const available = (getBlockDef(id)?.useAvailable ?? alwaysAvailable)();
  useEffect(() => {
    markBlockPresent(sectionKey, id, available);
  }, [sectionKey, id, available]);
  return null;
};

export function useSectionBlockIds(
  sectionId: string,
  desktopMode = false,
): { ids: string[]; visible: string[] } {
  const layout = useLayout();
  const ids = useMemo(() => blockOrder(sectionId, desktopMode), [sectionId, desktopMode]);
  return useMemo(
    () => ({ ids, visible: visibleIds(ids, layout.blocks[sectionId]) }),
    [ids, layout, sectionId],
  );
}

/** `lead`: blocks the section always shows first. */
export const SectionView: FC<{ sectionId: string; desktopMode?: boolean; lead?: string[] }> = ({ sectionId, desktopMode = false, lead }) => {
  const { ids, visible } = useSectionBlockIds(sectionId, desktopMode);
  const shown = useMemo(() => [...(lead ?? []), ...visible], [lead, visible]);
  return (
    <>
      {ids.map((id) => (
        <BlockProbe key={`probe:${id}`} sectionKey={sectionId} id={id} />
      ))}
      <PowerAwareBlocks ids={shown} />
    </>
  );
};
