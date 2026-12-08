import { describe, expect, it } from "vitest";

import { ruleFor, ruleKind } from "./colorRules";
import { withDraft, withoutCreated } from "./draft";
import type { HudSettings } from "./types";

const settings: HudSettings = { version: 1, enabled: true, mode: "v2", active: "gallery:horizonte", rateHz: 2, layouts: { a: { id: "a", name: "A", mode: "free", pieces: [] } } };
const layout = { id: "b", name: "B", mode: "free" as const, pieces: [] };

describe("draft in settings", () => {
  it("saves the draft without taking over, or takes over when used", () => {
    const saved = withDraft(settings, { layout, rateHz: 3 }, false);
    expect(saved).toMatchObject({ rateHz: 3, active: "gallery:horizonte" });
    expect(Object.keys(saved.layouts)).toEqual(["a", "b"]);
    expect(withDraft(settings, { layout, rateHz: 2 }, true).active).toBe("b");
  });

  it("takes a created design back and keeps what was in use", () => {
    const used = withDraft(settings, { layout, rateHz: 2 }, true);
    expect(withoutCreated(used, "b", "gallery:horizonte")).toMatchObject({ active: "gallery:horizonte", layouts: { a: settings.layouts.a } });
    expect(withoutCreated(settings, "b", "a").active).toBe("gallery:horizonte");
  });
});

describe("color by value choices", () => {
  it("names the rule and builds it for the metric", () => {
    expect(ruleKind(undefined)).toBe("off");
    expect(ruleKind(ruleFor("heat", "fps"))).toBe("heat");
    expect(ruleKind(ruleFor("performance", "fps"))).toBe("performance");
    expect(ruleFor("off", "fps")).toBeUndefined();
    expect(ruleFor("performance", "fps")?.stops[0].color).not.toBe(ruleFor("performance", "cpu_load")?.stops[0].color);
    expect(ruleKind(ruleFor("performance", "cpu_temp"))).toBe("performance");
  });
});
