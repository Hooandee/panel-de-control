// @vitest-environment happy-dom
import { describe, expect, it } from "vitest";

import { solidTitleBar } from "./solidTitleBar";

describe("solid title bar", () => {
  it("paints Decky's title bar with the menu's own background above any theme rule, and undoes it", () => {
    document.body.innerHTML = `<div id="menu" style="background-color: rgb(28, 28, 28)"><div class="T bar Panel" id="bar"><div class="T" id="title">Panel</div></div></div>`;
    const bar = document.getElementById("bar")!;
    const undo = solidTitleBar(document.getElementById("title"), "T");
    expect(bar.style.getPropertyValue("background-color")).toBe("rgb(28, 28, 28)");
    expect(bar.style.getPropertyPriority("background-color")).toBe("important");
    undo();
    expect(bar.style.backgroundColor).toBe("");
  });
});
