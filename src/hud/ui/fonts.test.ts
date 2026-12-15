// @vitest-environment happy-dom
import { describe, expect, it } from "vitest";

import { ensureFonts } from "./fonts";

describe("ensureFonts", () => {
  it("rewrites a sheet an older build left in the window, so new faces load without restarting Steam", () => {
    const old = document.createElement("style");
    old.id = "pdc-hud-v2-fonts";
    old.textContent = "@font-face{font-family:'PdcHud Inter';}";
    document.head.appendChild(old);
    ensureFonts(document);
    const sheets = document.querySelectorAll("#pdc-hud-v2-fonts");
    expect(sheets).toHaveLength(1);
    expect(sheets[0].textContent).toContain("PdcHud Seg7");
  });
});
