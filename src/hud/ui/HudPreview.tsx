import { FC, useLayoutEffect, useMemo, useRef } from "react";

import { groupsOf } from "../core/groups";
import { sampleSnapshot } from "../core/sample";
import type { Capabilities, HudLayout, HudSnapshot } from "../core/types";
import { ensureFonts } from "./fonts";
import { GroupView, type LiveSource } from "./pieces";

export const SCENE = [
  "radial-gradient(120% 70% at 70% 110%, #1b3b2a 0 40%, transparent 41%)",
  "radial-gradient(90% 60% at 20% 105%, #14301f 0 45%, transparent 46%)",
  "radial-gradient(circle at 60% 34%, #ffd9a0 0 5%, #ffb76b55 9%, transparent 16%)",
  "linear-gradient(180deg, #f2a65a 0%, #d4675b 28%, #5b3a6b 55%, #1d2440 75%, #0f1626 100%)",
].join(", ");

/** The design drawn on a stand-in game scene with sample data, at the screen's proportions. */
export const HudPreview: FC<{ layout: HudLayout; capabilities: Capabilities; locale: string; height: number }> = ({ layout, capabilities, locale, height }) => {
  const box = useRef<HTMLDivElement>(null);
  const source = useMemo<LiveSource>(() => {
    const snapshot: HudSnapshot = sampleSnapshot(capabilities);
    return { latest: () => snapshot, subscribe: () => () => undefined };
  }, [capabilities]);
  const groups = useMemo(() => groupsOf(layout, capabilities), [layout, capabilities]);
  useLayoutEffect(() => {
    if (box.current) ensureFonts(box.current.ownerDocument);
  }, []);
  return (
    <div
      ref={box}
      aria-hidden
      style={{
        position: "relative",
        width: "100%",
        height,
        overflow: "hidden",
        borderRadius: 10,
        background: SCENE,
        ["--pdc-hud-u" as string]: `${height / 100}px`,
        pointerEvents: "none",
      }}
    >
      {groups.map((group) => <GroupView key={group.key} group={group} source={source} locale={locale} />)}
    </div>
  );
};
