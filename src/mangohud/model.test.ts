import { describe, it, expect } from "vitest";
import {
  DEFAULT_MODEL,
  GROUPS,
  HudItem,
  METRICS,
  PRESETS,
  addMetricItem,
  addSeparator,
  addSpacer,
  addTextItem,
  blockGroupOf,
  blockMetricIds,
  canLabel,
  hasBlock,
  hexToRgb,
  listRows,
  matchingPresetKey,
  moveRow,
  normalizeHex,
  previewFontSizes,
  previewRows,
  removeRow,
  rgbToHex,
  setMetricLabel,
  setSpacerSizeAt,
  setTextAt,
  toggleMetricItem,
} from "./model";

const metrics = (...ids: string[]): HudItem[] => ids.map((id) => ({ kind: "metric", id: id as never }));

describe("default model", () => {
  it("defines MangoHud's independent secondary font size", () => {
    expect(DEFAULT_MODEL).toHaveProperty("fontSizeSecondary", 13);
    expect(DEFAULT_MODEL).not.toHaveProperty("separateTextSize");
  });
});

describe("preview font sizes", () => {
  it("mirrors MangoHud's main, small, auxiliary and media font roles", () => {
    expect(previewFontSizes({
      ...DEFAULT_MODEL,
      fontSize: 40,
      fontSizeSecondary: 22,
      fontSizeText: 30,
      fontScale: 1.5,
    })).toEqual({
      main: 30,
      small: 16.5,
      auxiliary: 16.5,
      media: 12.38,
    });

    expect(previewFontSizes({
      ...DEFAULT_MODEL,
      fontSize: 40,
      fontSizeSecondary: 40,
      noSmallFont: true,
    })).toMatchObject({ main: 20, small: 20, auxiliary: 20 });
  });
});

describe("previewRows", () => {
  it("collapses consecutive same-group GPU/CPU metrics into ONE row with a cell each", () => {
    const rows = previewRows({ ...DEFAULT_MODEL, items: metrics("cpu", "cpu_temp", "cpu_power") });
    expect(rows.length).toBe(1);
    const row = rows[0];
    expect(row.kind).toBe("group");
    if (row.kind === "group") {
      expect(row.label).toBe("CPU");
      expect(row.cells).toEqual(["41%", "62°C", "12W"]);
    }
  });

  it("leaves out metrics the machine cannot read", () => {
    const rows = previewRows(
      { ...DEFAULT_MODEL, items: metrics("cpu", "cpu_power", "gpu", "gpu_power") },
      {},
      ["cpu_power", "gpu_power"],
    );
    expect(rows.map((r) => (r.kind === "group" ? r.cells : null))).toEqual([["41%"], ["74%"]]);
  });

  it("keeps non-mergeable metrics (fps, ram) as their own lines", () => {
    const rows = previewRows({ ...DEFAULT_MODEL, items: metrics("fps", "ram") });
    expect(rows.map((r) => r.kind)).toEqual(["line", "line"]);
    expect(rows.map((r) => (r.kind === "line" ? r.value : ""))).toEqual(["60", "9.2G"]);
  });

  it("collapses consecutive battery metrics into ONE row tinted by the battery colour", () => {
    const rows = previewRows({
      ...DEFAULT_MODEL,
      items: metrics("battery", "battery_watt", "battery_time"),
      colors: { ...DEFAULT_MODEL.colors, battery: "aabbcc" },
    });
    expect(rows.length).toBe(1);
    const row = rows[0];
    expect(row.kind).toBe("group");
    if (row.kind === "group") {
      expect(row.label).toBe("BAT");
      expect(row.labelColor).toBe("#aabbcc");
      expect(row.cells).toEqual(["82%", "12W", "2:41"]);
    }
  });

  it("does NOT merge a group broken by another item in between", () => {
    const rows = previewRows({ ...DEFAULT_MODEL, items: metrics("gpu", "fps", "gpu_temp") });
    expect(rows.map((r) => r.kind)).toEqual(["group", "line", "group"]);
  });

  it("tints a group row LABEL by its category and its VALUES by text colour", () => {
    const [row] = previewRows({
      ...DEFAULT_MODEL,
      items: metrics("gpu"),
      colors: { ...DEFAULT_MODEL.colors, gpu: "112233", text: "eeeeee" },
    });
    if (row.kind === "group") {
      expect(row.labelColor).toBe("#112233");
      expect(row.valueColor).toBe("#eeeeee");
    }
  });

  it("tints the fps value with its own (solid) colour, not text colour", () => {
    const [row, avg] = previewRows({
      ...DEFAULT_MODEL,
      items: metrics("fps", "fps_metrics"),
      colors: { ...DEFAULT_MODEL.colors, fps: "abcdef", fpsLabel: "ff00ff", text: "111111" },
    });
    expect(row).toMatchObject({ kind: "line", labelColor: "#ff00ff", valueColor: "#abcdef" });
    expect(avg).toMatchObject({ kind: "line", labelColor: "#ff00ff", valueColor: "#111111" });
  });

  it("tints frametime with frametime colour and other values with text colour", () => {
    const model = { ...DEFAULT_MODEL, colors: { ...DEFAULT_MODEL.colors, frametime: "222222", text: "999999" } };
    const ft = previewRows({ ...model, items: metrics("frametime") })[0];
    if (ft.kind === "line") expect(ft.valueColor).toBe("#222222");
    const time = previewRows({ ...model, items: metrics("time") })[0];
    if (time.kind === "line") expect(time.valueColor).toBe("#999999");
  });

  it("uses the custom label on a group row (gpu) and a line (fps)", () => {
    const g = previewRows({ ...DEFAULT_MODEL, items: [{ kind: "metric", id: "gpu", label: "Grafica" }] })[0];
    if (g.kind === "group") expect(g.label).toBe("Grafica");
    const f = previewRows({ ...DEFAULT_MODEL, items: [{ kind: "metric", id: "fps", label: "Cuadros" }] })[0];
    if (f.kind === "line") expect(f.label).toBe("Cuadros");
  });

  it("renders custom text (in text colour) and separators interleaved, in order", () => {
    const rows = previewRows({
      ...DEFAULT_MODEL,
      colors: { ...DEFAULT_MODEL.colors, text: "cccccc" },
      items: [
        { kind: "metric", id: "fps" },
        { kind: "separator", id: "s" },
        { kind: "text", id: "a", text: "Mi PC" },
      ],
    });
    expect(rows.map((r) => r.kind)).toEqual(["line", "separator", "line"]);
    const text = rows[2];
    if (text.kind === "line") {
      expect(text.value).toBe("Mi PC");
      expect(text.valueColor).toBe("#cccccc");
    }
  });

  it("classifies added text as auxiliary regardless of the unit-size toggle", () => {
    const items: HudItem[] = [{ kind: "text", id: "a", text: "x" }];
    const small = previewRows({ ...DEFAULT_MODEL, items })[0];
    const big = previewRows({ ...DEFAULT_MODEL, items, noSmallFont: true })[0];
    if (small.kind === "line") expect(small.fontRole).toBe("auxiliary");
    if (big.kind === "line") expect(big.fontRole).toBe("auxiliary");
  });

  it("is empty when nothing is selected", () => {
    expect(previewRows({ ...DEFAULT_MODEL, items: [] })).toEqual([]);
  });
});

describe("blocks (GPU/CPU one expandable row each)", () => {
  it.each([
    ["gpu", "gpu"], ["vram", "gpu"], ["cpu_temp", "cpu"],
    ["battery", "battery"], ["device_battery", "battery"],
    ["fps", null], ["ram", null],
  ] as const)("maps %s to its block", (metric, group) => {
    expect(blockGroupOf(metric)).toBe(group);
  });

  it("blockMetricIds lists every sub-metric of a group", () => {
    expect(blockMetricIds("gpu")).toContain("vram");
    expect(blockMetricIds("cpu")).toContain("cores");
    expect(blockMetricIds("battery")).toContain("battery_watt");
  });

  it("listRows collapses a contiguous battery run into one block row", () => {
    const rows = listRows(metrics("fps", "battery", "battery_watt", "ram"));
    expect(rows.map((r) => r.kind)).toEqual(["metric", "block", "metric"]);
    const block = rows[1];
    if (block.kind === "block") {
      expect(block.group).toBe("battery");
      expect(block.ids).toEqual(["battery", "battery_watt"]);
    }
  });

  it("listRows collapses a contiguous GPU run into one block row", () => {
    const rows = listRows(metrics("fps", "gpu", "gpu_temp", "ram"));
    expect(rows.map((r) => r.kind)).toEqual(["metric", "block", "metric"]);
    const block = rows[1];
    if (block.kind === "block") {
      expect(block.group).toBe("gpu");
      expect(block.ids).toEqual(["gpu", "gpu_temp"]);
      expect(block.start).toBe(1);
      expect(block.len).toBe(2);
    }
  });

  it("addMetricItem keeps a block-group metric contiguous with its block", () => {
    // gpu_temp inserted right after the existing gpu run, not appended past fps
    const next = addMetricItem(metrics("gpu", "fps"), "gpu_temp");
    expect(next).toEqual(metrics("gpu", "gpu_temp", "fps"));
  });

  it("addMetricItem inserts the required parent before a new block child", () => {
    expect(addMetricItem(metrics("fps"), "battery_watt"))
      .toEqual(metrics("fps", "battery", "battery_watt"));
  });

  it("addMetricItem appends a standalone metric and is a no-op if present", () => {
    expect(addMetricItem(metrics("fps"), "ram")).toEqual(metrics("fps", "ram"));
    expect(addMetricItem(metrics("fps"), "fps")).toEqual(metrics("fps"));
  });

  it("hasBlock is true when any member metric is present", () => {
    expect(hasBlock(metrics("vram"), "gpu")).toBe(true);
    expect(hasBlock(metrics("fps"), "gpu")).toBe(false);
  });

  it("removeRow drops a whole block, and a single row otherwise", () => {
    const items = metrics("fps", "gpu", "gpu_temp", "ram");
    expect(removeRow(items, 1)).toEqual(metrics("fps", "ram")); // block row
    expect(removeRow(items, 0)).toEqual(metrics("gpu", "gpu_temp", "ram")); // single
  });

  it("moveRow moves a whole block as a unit and clamps at the ends", () => {
    const items = metrics("fps", "gpu", "gpu_temp"); // rows: [fps], [gpu block]
    expect(moveRow(items, 0, 1)).toEqual(metrics("gpu", "gpu_temp", "fps"));
    expect(moveRow(items, 1, 1)).toEqual(items); // clamp
    expect(moveRow(items, 0, -1)).toEqual(items); // clamp
  });
});

describe("item helpers", () => {
  it("toggleMetricItem adds then removes", () => {
    const added = toggleMetricItem(metrics("fps"), "ram");
    expect(added).toEqual(metrics("fps", "ram"));
    expect(toggleMetricItem(added, "fps")).toEqual(metrics("ram"));
  });

  it("toggleMetricItem never removes a required block parent", () => {
    expect(toggleMetricItem(metrics("battery", "battery_watt"), "battery"))
      .toEqual(metrics("battery", "battery_watt"));
  });

  it("addTextItem / addSeparator append the right item", () => {
    expect(addTextItem(metrics("fps"), "x", "hola")[1]).toEqual({ kind: "text", id: "x", text: "hola" });
    expect(addSeparator(metrics("fps"), "s")[1]).toEqual({ kind: "separator", id: "s" });
  });

  it("setMetricLabel sets and clears the label on a labellable metric only", () => {
    const set = setMetricLabel(metrics("fps"), "fps", "Cuadros");
    expect(set[0]).toEqual({ kind: "metric", id: "fps", label: "Cuadros" });
    expect(setMetricLabel(set, "fps", "  ")).toEqual(metrics("fps")); // blank clears
    expect(setMetricLabel(metrics("vram"), "vram", "x")).toEqual(metrics("vram")); // not labellable
  });

  it("setTextAt edits a text item", () => {
    const items: HudItem[] = [{ kind: "text", id: "a", text: "old" }];
    expect(setTextAt(items, 0, "new")[0]).toEqual({ kind: "text", id: "a", text: "new" });
  });
});

describe("canLabel", () => {
  it.each([
    ["fps", true], ["cpu", true], ["gpu", true],
    ["pdc_tdp", true], ["pdc_power", true],
    ["vram", false], ["battery", false],
  ] as const)("reports whether %s has a configurable label", (metric, expected) => {
    expect(canLabel(metric)).toBe(expected);
  });
});

describe("pdc (Panel de Control) metrics", () => {
  it("has a pdc group listing all plugin-state metrics", () => {
    const pdc = GROUPS.find((g) => g.key === "pdc");
    expect(pdc?.ids).toEqual([
      "pdc_tdp", "pdc_tdp_learn", "pdc_auto_tdp", "pdc_fan", "pdc_fan_rpm", "pdc_eco",
      "pdc_profile", "pdc_power", "pdc_charge", "pdc_bat_health", "pdc_bat_power",
      "pdc_bat_time", "pdc_smt", "pdc_boost", "pdc_cores", "pdc_gpu_clock", "pdc_model",
    ]);
  });
  it("renders a pdc metric with the latest honest backend value", () => {
    const rows = previewRows(
      { ...DEFAULT_MODEL, items: [{ kind: "metric", id: "pdc_tdp" }] },
      { pdc_tdp: "17W" },
    );
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({
      kind: "line",
      label: "TDP",
      value: "17W",
      fontRole: "auxiliary",
    });
  });

  it("renders a dash when a pdc value has not been observed", () => {
    const rows = previewRows({ ...DEFAULT_MODEL, items: [{ kind: "metric", id: "pdc_model" }] });
    expect(rows[0]).toMatchObject({ kind: "line", label: "Equipo", value: "-" });
  });

  it("uses the HUD locale for default pdc labels", () => {
    const rows = previewRows({
      ...DEFAULT_MODEL,
      locale: "en",
      items: [
        { kind: "metric", id: "pdc_power" },
        { kind: "metric", id: "pdc_model" },
      ],
    });

    expect(rows).toEqual([
      expect.objectContaining({ label: "Power" }),
      expect.objectContaining({ label: "Device" }),
    ]);
  });
});

describe("spacer", () => {
  it("addSpacer appends a spacer with a default small size", () => {
    expect(addSpacer(metrics("fps"), "sp1")[1]).toEqual({ kind: "spacer", id: "sp1", size: "small" });
    expect(addSpacer(metrics("fps"), "sp1", "large")[1]).toEqual({ kind: "spacer", id: "sp1", size: "large" });
  });
  it("setSpacerSizeAt changes the size of a spacer only", () => {
    const items: HudItem[] = [{ kind: "spacer", id: "sp1", size: "small" }];
    expect(setSpacerSizeAt(items, 0, "medium")[0]).toEqual({ kind: "spacer", id: "sp1", size: "medium" });
    // no-op on a non-spacer item
    expect(setSpacerSizeAt(metrics("fps"), 0, "large")).toEqual(metrics("fps"));
  });
  it("listRows keeps a spacer as its own row and previewRows emits a spacer row", () => {
    const items: HudItem[] = [{ kind: "metric", id: "fps" }, { kind: "spacer", id: "sp1", size: "medium" }];
    expect(listRows(items).map((r) => r.kind)).toEqual(["metric", "spacer"]);
    const rows = previewRows({ ...DEFAULT_MODEL, items });
    expect(rows.map((r) => r.kind)).toEqual(["line", "spacer"]);
    const sp = rows[1];
    if (sp.kind === "spacer") expect(sp.size).toBe("medium");
  });
  it("moveRow and removeRow treat a spacer as a single row", () => {
    const items: HudItem[] = [{ kind: "metric", id: "fps" }, { kind: "spacer", id: "sp1", size: "small" }];
    expect(moveRow(items, 1, -1)).toEqual([items[1], items[0]]);
    expect(removeRow(items, 1)).toEqual([items[0]]);
  });
});

describe("colour maths", () => {
  it("rgbToHex pads + clamps each channel", () => {
    expect(rgbToHex({ r: 0, g: 0, b: 0 })).toBe("000000");
    expect(rgbToHex({ r: 255, g: 16, b: 5 })).toBe("ff1005");
    expect(rgbToHex({ r: 300, g: -5, b: 10 })).toBe("ff000a"); // clamped
  });
  it("hexToRgb parses 6- and 3-digit, tolerates '#', black on garbage", () => {
    expect(hexToRgb("#ff1005")).toEqual({ r: 255, g: 16, b: 5 });
    expect(hexToRgb("f00")).toEqual({ r: 255, g: 0, b: 0 });
    expect(hexToRgb("nope")).toEqual({ r: 0, g: 0, b: 0 });
  });
  it("hex round-trips through rgb", () => {
    expect(rgbToHex(hexToRgb("6ee7b7"))).toBe("6ee7b7");
  });
  it("normalizeHex returns clean hex or null", () => {
    expect(normalizeHex("#ABCDEF")).toBe("abcdef");
    expect(normalizeHex("abc")).toBe("aabbcc");
    expect(normalizeHex("12")).toBeNull();
  });
});

describe("catalog + presets + groups", () => {
  it("every metric has a category that exists in the default colors", () => {
    for (const m of METRICS) expect(Object.keys(DEFAULT_MODEL.colors)).toContain(m.category);
  });
  it("presets reference only catalog ids", () => {
    const ids = new Set(METRICS.map((m) => m.id));
    for (const list of Object.values(PRESETS)) for (const id of list) expect(ids.has(id)).toBe(true);
  });
  it("groups cover every catalog metric exactly once", () => {
    const grouped = GROUPS.flatMap((g) => g.ids).sort();
    expect(grouped).toEqual(METRICS.map((m) => m.id).sort());
  });

  it("matches a preset from metric order while ignoring custom rows", () => {
    const items: HudItem[] = [
      { kind: "text", id: "title", text: "Stats" },
      ...metrics("fps", "gpu"),
      { kind: "separator", id: "separator" },
    ];
    const presets = {
      minimal: ["fps"],
      balanced: ["fps", "gpu"],
    } as const;

    expect(matchingPresetKey(items, presets)).toBe("balanced");
    expect(matchingPresetKey(metrics("gpu", "fps"), presets)).toBeNull();
  });
});

describe("frametime graph", () => {
  it("is opt-in and independent of the numeric frametime and FPS", () => {
    expect(DEFAULT_MODEL.items).not.toContainEqual({ kind: "metric", id: "frame_timing" });
    const items = addMetricItem([], "frame_timing");
    expect(items).toEqual([{ kind: "metric", id: "frame_timing" }]);
    expect(addMetricItem(items, "frame_timing")).toEqual(items);
    expect(toggleMetricItem(items, "frame_timing")).toEqual([]);
  });
  it("keeps graph order and uses the existing frametime colour", () => {
    const model = { ...DEFAULT_MODEL, colors: { ...DEFAULT_MODEL.colors, frametime: "123456" }, items: metrics("fps", "frame_timing", "gpu") };
    expect(previewRows(model).map(row => row.kind)).toEqual(["line", "graph", "group"]);
    expect(previewRows(model)[1]).toMatchObject({ kind: "graph", color: "#123456" });
  });
});
