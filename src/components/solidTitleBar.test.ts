// @vitest-environment happy-dom
import { describe, expect, it } from "vitest";

import { keepTitleBarSolid, solidTitleBar } from "./solidTitleBar";

describe("solid title bar", () => {
  it("paints Decky's title bar with the menu's own background above any theme rule, and undoes it", () => {
    document.body.innerHTML = `<div id="menu" style="background-color: rgb(28, 28, 28)"><div class="T bar Panel" id="bar" style="position: sticky"><div class="T" id="title">Panel</div></div></div>`;
    const bar = document.getElementById("bar")!;
    const undo = solidTitleBar(document.getElementById("title"), "T");
    expect(bar.style.getPropertyValue("background-color")).toBe("rgb(28, 28, 28)");
    expect(bar.style.getPropertyPriority("background-color")).toBe("important");
    undo();
    expect(bar.style.backgroundColor).toBe("");
  });

  it("leaves a bar the theme lets scroll with the page", () => {
    document.body.innerHTML = `<div style="background-color: rgb(28, 28, 28)"><div class="T" id="bar" style="position: relative"><div class="T" id="title">Panel</div></div></div>`;
    solidTitleBar(document.getElementById("title"), "T");
    expect(document.getElementById("bar")!.style.backgroundColor).toBe("");
  });

  it("drops the paint once a theme stylesheet arriving later lets the bar scroll with the page", async () => {
    document.head.innerHTML = "";
    document.body.innerHTML = `<div style="background-color: rgb(28, 28, 28)"><div class="T" id="bar" style="position: sticky"><div class="T" id="title">Panel</div></div></div>`;
    const bar = document.getElementById("bar")!;
    const stop = keepTitleBarSolid(document.getElementById("title"), "T");
    expect(bar.style.backgroundColor).toBe("rgb(28, 28, 28)");
    const sheet = document.createElement("style");
    sheet.textContent = "#bar { position: relative !important; }";
    document.head.append(sheet);
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(bar.style.backgroundColor).toBe("");
    stop();
  });
});
