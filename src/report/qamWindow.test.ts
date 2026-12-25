import { describe, expect, it, vi } from "vitest";

vi.mock("../system/uiActivity", () => ({ findQamNavigationDocument: () => null }));
vi.mock("../qamDocument", () => ({ onQamDocument: () => () => {} }));

import { qamWindowReport } from "./qamWindow";

describe("qamWindowReport", () => {
  it("measures the quick access window, and says nothing when there is none", () => {
    const block = { getBoundingClientRect: () => ({ left: 0, right: 348.4, width: 348.4, height: 534 }) };
    const doc = {
      defaultView: { innerWidth: 947, innerHeight: 534, devicePixelRatio: 2.03 },
      querySelectorAll: () => [block],
    } as unknown as Document;
    expect(qamWindowReport(doc)).toEqual({ width: 947, height: 534, scale: 2.03, panel_width: 348 });
    expect(qamWindowReport(null)).toEqual({});
  });
});
