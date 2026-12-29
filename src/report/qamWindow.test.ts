// @vitest-environment happy-dom
import { describe, expect, it, vi } from "vitest";

vi.mock("../system/uiActivity", () => ({ findQamNavigationDocument: () => null }));
vi.mock("../qamDocument", () => ({ onQamDocument: () => () => {} }));

import { qamWindowReport } from "./qamWindow";

describe("qamWindowReport", () => {
  it("says when Steam's styles do not reach the title", () => {
    document.body.innerHTML = '<div data-pdc-title="">Panel de Control</div>';
    expect(qamWindowReport(document)).toMatchObject({ title_padding: 0 });
    document.querySelector<HTMLElement>("[data-pdc-title]")!.style.paddingLeft = "16px";
    expect(qamWindowReport(document)).toMatchObject({ title_padding: 16 });
  });

  it("measures the quick access window, and says nothing when there is none", () => {
    const block = { getBoundingClientRect: () => ({ left: 0, right: 348.4, width: 348.4, height: 534 }) };
    const doc = {
      defaultView: { innerWidth: 947, innerHeight: 534, devicePixelRatio: 2.03 },
      querySelectorAll: () => [block],
      querySelector: () => null,
    } as unknown as Document;
    expect(qamWindowReport(doc)).toEqual({ width: 947, height: 534, scale: 2.03, panel_width: 348 });
    expect(qamWindowReport(null)).toEqual({});
  });
});
