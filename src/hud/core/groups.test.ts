import { describe, expect, it } from "vitest";

import { groupsOf, metricsOf } from "./groups";
import type { HudLayout, HudPiece } from "./types";

const style = { font: "inter", size: 3, color: "#ffffff", opacity: 1, radius: 0, shadow: "none", label: true, unit: true } as const;
const piece = (id: string, extra: Partial<HudPiece> = {}): HudPiece => ({ id, kind: "metric", metric: "fps", shape: "text", x: 0.1, y: 0.1, anchor: "tl", style, ...extra });

describe("overlay groups", () => {
  it("in free mode every piece stands alone at its own spot", () => {
    const layout: HudLayout = { id: "l", name: "L", mode: "free", pieces: [piece("a"), piece("b", { x: 0.5, group: "g" })] };
    const groups = groupsOf(layout);
    expect(groups.map((g) => g.pieces.map((p) => p.id))).toEqual([["a"], ["b"]]);
    expect(groups[1]).toMatchObject({ x: 0.5, y: 0.1, anchor: "tl" });
  });

  it("in stack mode pieces of a group share the first piece's spot, in order", () => {
    const layout: HudLayout = {
      id: "l", name: "L", mode: "stack",
      pieces: [piece("a", { group: "top" }), piece("b", { x: 0.9, group: "side", anchor: "tr" }), piece("c", { x: 0.7, group: "top" })],
    };
    const groups = groupsOf(layout);
    expect(groups.map((g) => [g.key, g.pieces.map((p) => p.id)])).toEqual([["top", ["a", "c"]], ["side", ["b"]]]);
    expect(groups[0]).toMatchObject({ x: 0.1, anchor: "tl" });
  });

  it("stack pieces without a group stack together by anchor", () => {
    const layout: HudLayout = { id: "l", name: "L", mode: "stack", pieces: [piece("a"), piece("b", { x: 0.3 })] };
    expect(groupsOf(layout).map((g) => g.pieces.length)).toEqual([2]);
  });

  it("lists the metrics a layout needs, once, without local ones or text", () => {
    const layout: HudLayout = {
      id: "l", name: "L", mode: "free",
      pieces: [piece("a"), piece("b", { metric: "clock" }), piece("c", { metric: "cpu_temp" }), piece("d"), { ...piece("e"), kind: "text", metric: undefined, text: "hi" }],
    };
    expect(metricsOf(layout).sort()).toEqual(["cpu_temp", "fps"]);
  });
});

describe("group flow", () => {
  it("passes the layout's flow and gap to every group, with rows and 0.8 by default", () => {
    const base: HudLayout = { id: "l", name: "L", mode: "stack", pieces: [piece("a", { group: "g" })] };
    expect(groupsOf(base)[0]).toMatchObject({ flow: "row", gap: 0.8 });
    expect(groupsOf({ ...base, flow: "column", gap: 0 })[0]).toMatchObject({ flow: "column", gap: 0 });
    expect(groupsOf({ ...base, mode: "free", flow: "column", gap: 2 })[0]).toMatchObject({ flow: "column", gap: 2 });
  });
});
