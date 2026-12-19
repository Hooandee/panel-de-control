import { describe, expect, it } from "vitest";

import type { CssLoaderPatch } from "./cssLoaderTypes";
import { groupThemePatches } from "./patchGroups";
import { parseThemePatchLabels } from "./themePatchLabels";

function patch(name: string): CssLoaderPatch {
  return { name, defaultValue: "No", value: "No", options: ["No", "Yes"], type: "checkbox", rawType: "checkbox" };
}

describe("groupThemePatches", () => {
  it("separates game details from appearance and section ownership", () => {
    const groups = groupThemePatches([
      patch("Ficha: logo"), patch("Color de acento"), patch("Estilizar detalles del juego"), patch("Ficha: HLTB"),
    ], "hooandee-cromo");
    expect(groups).toEqual([
      { id: "appearance", patches: [patch("Color de acento")] },
      { id: "gameDetails", patches: [patch("Ficha: logo"), patch("Ficha: HLTB")] },
      { id: "sections", patches: [patch("Estilizar detalles del juego")] },
    ]);
  });

  it("organizes known controls and keeps unmatched controls visible", () => {
    const groups = groupThemePatches([
      patch("Cover grid columns"),
      patch("Animated transitions"),
      patch("Reduced blur performance"),
      patch("Navigation compatibility"),
      patch("Accent color"),
    ]);

    expect(groups.map((group) => [group.id, group.patches.map((item) => item.name)]))
      .toEqual([
        ["appearance", ["Accent color"]],
        ["grid", ["Cover grid columns"]],
        ["animations", ["Animated transitions"]],
        ["performance", ["Reduced blur performance"]],
        ["compatibility", ["Navigation compatibility"]],
      ]);
  });

  it("groups cover shape with the grid and floating covers with animations", () => {
    const groups = groupThemePatches([patch("Forma de las portadas"), patch("Flotación de los juegos")]);

    expect(groups.map((group) => [group.id, group.patches.map((item) => item.name)]))
      .toEqual([
        ["grid", ["Forma de las portadas"]],
        ["animations", ["Flotación de los juegos"]],
      ]);
  });

  it("gathers every Hooandee theme's section toggles at the end", () => {
    const groups = groupThemePatches([
      patch("Estilizar Inicio"),
      patch("Posición de la parrilla"),
      patch("Estilizar QAM y Decky"),
    ], "hooandee-luminous-atlas");

    expect(groups[groups.length - 1]).toEqual({
      id: "sections",
      patches: [patch("Estilizar Inicio"), patch("Estilizar QAM y Decky")],
    });
  });

  it("drops a Hooandee theme's CSS Loader heading, since Panel titles its own groups", () => {
    const heading: CssLoaderPatch = { name: "Secciones", defaultValue: "Secciones", value: "Secciones", options: ["Secciones"], type: "none", rawType: "none" };
    const groups = groupThemePatches([heading, patch("Estilizar Inicio")], "hooandee-luminous-atlas");

    expect(groups).toEqual([{ id: "sections", patches: [patch("Estilizar Inicio")] }]);
  });

  it("keeps a third-party theme's headings visible", () => {
    const heading: CssLoaderPatch = { name: "Colors", defaultValue: "-", value: "-", options: ["-"], type: "none", rawType: "none" };

    expect(groupThemePatches([heading], "someone-else")).toEqual([{ id: "appearance", patches: [heading] }]);
  });

  it("does not treat a third-party theme's toggles as sections", () => {
    const groups = groupThemePatches([patch("Estilizar Inicio")], "someone-else");

    expect(groups.map((group) => group.id)).toEqual(["appearance"]);
  });

  it("moves the options a theme labels as extra to a last group of their own", () => {
    const labels = parseThemePatchLabels({
      "Oscuridad del fondo": { group: "extra" },
      "Banner de la ficha": { group: "extra" },
    });
    const groups = groupThemePatches([
      patch("Banner de la ficha"),
      patch("Acento"),
      patch("Estilizar Inicio"),
      patch("Oscuridad del fondo"),
      patch("Movimiento"),
    ], "hooandee-eclipse", labels);

    expect(groups.map((group) => [group.id, group.patches.map((item) => item.name)]))
      .toEqual([
        ["appearance", ["Acento"]],
        ["animations", ["Movimiento"]],
        ["sections", ["Estilizar Inicio"]],
        ["extra", ["Banner de la ficha", "Oscuridad del fondo"]],
      ]);
  });
});
