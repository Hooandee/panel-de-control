import { describe, expect, it } from "vitest";

import { groupsOf, isUnsupported, metricsOf } from "./groups";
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

describe("pieces the machine has no sensor for", () => {
  const stack: HudLayout = {
    id: "l", name: "L", mode: "stack",
    pieces: [piece("fps", { group: "g" }), piece("tdp", { metric: "tdp", group: "g" }), piece("bat", { metric: "battery", group: "g" }), piece("note", { kind: "text", metric: undefined, group: "g" })],
  };

  it("only a capability that is false counts: an unknown or missing map means nothing is missing", () => {
    expect(isUnsupported(piece("a", { metric: "tdp" }), { tdp: false })).toBe(true);
    expect(isUnsupported(piece("a", { metric: "tdp" }), { tdp: true })).toBe(false);
    expect(isUnsupported(piece("a", { metric: "tdp" }), {})).toBe(false);
    expect(isUnsupported(piece("a", { metric: "tdp" }), undefined)).toBe(false);
    expect(isUnsupported(piece("a", { kind: "text", metric: undefined }), { tdp: false })).toBe(false);
  });

  it("a stack group closes up around them and keeps the position of what is left", () => {
    const groups = groupsOf(stack, { tdp: false, battery: false });
    expect(groups.map((g) => g.pieces.map((p) => p.id))).toEqual([["fps", "note"]]);
    expect(groupsOf({ ...stack, pieces: stack.pieces.slice(1) }, { tdp: false })[0].pieces.map((p) => p.id)).toEqual(["bat", "note"]);
  });

  it("a group with nothing left disappears, and free pieces vanish alone", () => {
    expect(groupsOf({ ...stack, pieces: stack.pieces.slice(1, 3) }, { tdp: false, battery: false })).toEqual([]);
    expect(groupsOf({ ...stack, mode: "free" }, { tdp: false }).map((g) => g.key)).toEqual(["fps", "bat", "note"]);
  });

  it("frame metrics follow the fps capability", () => {
    const frames: HudLayout = { id: "l", name: "L", mode: "stack", pieces: [piece("a", { metric: "fps" }), piece("b", { metric: "frametime" }), piece("c", { metric: "low1" }), piece("d", { metric: "cpu_load" })] };
    expect(groupsOf(frames, { fps: false, low1: false, frametime: false })[0].pieces.map((p) => p.id)).toEqual(["d"]);
  });

  it("no data yet is not a reason to hide, and the stream is not asked for what is missing", () => {
    expect(groupsOf(stack, { tdp: true, battery: true })[0].pieces).toHaveLength(4);
    expect(metricsOf(stack, { tdp: false, battery: false })).toEqual(["fps"]);
    expect(metricsOf(stack)).toEqual(["fps", "tdp", "battery"]);
  });

  it("the saved design is not touched", () => {
    const before = structuredClone(stack);
    groupsOf(stack, { tdp: false });
    expect(stack).toEqual(before);
  });
});

describe("piece fallback and pairing", () => {
  const bat = piece("bat", { metric: "battery", fallback: "gpu_temp" });
  const layout: HudLayout = { id: "l", name: "L", mode: "stack", pieces: [piece("temp", { metric: "cpu_temp", pairWith: "bat" }), piece("fps"), bat] };
  const drawn = (caps: Parameters<typeof groupsOf>[1]) => groupsOf(layout, caps).flatMap((g) => g.pieces.map((p) => [p.id, p.metric]));

  it("draws the original metric when it is supported", () => {
    expect(drawn({})).toEqual([["temp", "cpu_temp"], ["fps", "fps"], ["bat", "battery"]]);
  });

  it("draws the fallback when the metric is missing and the fallback is not", () => {
    expect(drawn({ battery: false })).toEqual([["temp", "cpu_temp"], ["fps", "fps"], ["bat", "gpu_temp"]]);
    expect(metricsOf(layout, { battery: false }).sort()).toEqual(["cpu_temp", "fps", "gpu_temp"]);
  });

  it("drops the color rule of the substituted piece", () => {
    const withRule = { ...layout, pieces: [{ ...bat, style: { ...style, colorRule: { stops: [{ at: 0, color: "#ff0000" }] } } }] };
    expect(groupsOf(withRule, { battery: false })[0].pieces[0].style.colorRule).toBeUndefined();
  });

  it("drops a label override, which named the missing metric", () => {
    const named = { ...layout, pieces: [{ ...bat, text: "bat" }] };
    const shown = groupsOf(named, { battery: false })[0].pieces[0];
    expect(shown.metric).toBe("gpu_temp");
    expect(shown.text).toBeUndefined();
    expect(groupsOf(named, {})[0].pieces[0].text).toBe("bat");
  });

  it("hides the piece, and the one paired with it, when neither metric exists", () => {
    expect(drawn({ battery: false, gpu_temp: false })).toEqual([["fps", "fps"]]);
  });

  it("keeps a piece whose paired partner is only hidden by the user", () => {
    const hiddenBat = { ...layout, pieces: layout.pieces.map((p) => (p.id === "bat" ? { ...p, hidden: true } : p)) };
    expect(groupsOf(hiddenBat, {}).flatMap((g) => g.pieces.map((p) => p.id))).toEqual(["temp", "fps"]);
  });

  it("isUnsupported keeps describing the piece's own metric", () => {
    expect(isUnsupported(bat, { battery: false })).toBe(true);
  });
});
