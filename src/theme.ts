import type { CSSProperties } from "react";

import { currentAccentHex, currentAccentRgb, getAccentId } from "./system/accentColor";
import { getThemeTokensVersion, themeColorOverride, themeLabelTransform, themeRadiusOverride, themeSizeOverride } from "./system/themeTokens";

// PdC UI design tokens - the shared visual language for every Panel de Control screen.
// Keep this lightweight (no CSS-in-JS lib): plain objects consumed via inline styles.
const color = {
  surface: "#060608",
  surfaceRaised: "#0c0c10",
  hairline: "rgba(255,255,255,0.06)",
  textPrimary: "rgba(255,255,255,0.92)",
  textMuted: "rgba(255,255,255,0.45)",
  // Signature accent, user-selectable (a getter → the live hex). Also the colour of
  // every card/section TITLE icon; the exception is a "green" feature card
  // (eco/learning/adaptive), whose title icon uses `ok`.
  get accent(): string {
    return currentAccentHex();
  },
  // The accent as "r,g,b" for rgba() tints.
  get accentRgb(): string {
    return currentAccentRgb();
  },
  // Text/icon color on top of `accent` (e.g. the Apply button label) — a deep
  // navy so light-on-accent stays legible without a pure-black hard edge.
  onAccent: "#06121f",
  warn: "#ffb454",
  ok: "#7ee0a0",
  // Hot/over-limit red (thermal scale "limit" zone) — beyond `warn`/`boost`.
  danger: "#e05a5a",
  // Warm/bright orange for the transient HW-boost segment on the power arc — a
  // hotter tone than `warn` so it reads as "extra on top", not a warning.
  boost: "#ff8a3d",
  // Manual TDP requests outside the range Panel de Control stands behind.
  extra: "#b98cff",
  extraLow: "#8fd8ff",
  brightness: "#f5c542",
} as const;

const radius = { sm: 8, md: 14, lg: 20 } as const;

// Surfaces, text, radii and selection can be restyled by the active CSS Loader theme
// (./system/themeTokens); the values above stay Panel's own look.
const themedColor = Object.create(color, {
  surface: { enumerable: true, get: () => themeColorOverride("surface") ?? color.surface },
  surfaceRaised: { enumerable: true, get: () => themeColorOverride("surfaceRaised") ?? color.surfaceRaised },
  hairline: { enumerable: true, get: () => themeColorOverride("hairline") ?? color.hairline },
  // The edge of a card, tile or idle chip; dividers and gauge tracks keep `hairline`.
  outline: { enumerable: true, get: () => themeColorOverride("outline") ?? themedColor.hairline },
  textPrimary: { enumerable: true, get: () => themeColorOverride("textPrimary") ?? color.textPrimary },
  textMuted: { enumerable: true, get: () => themeColorOverride("textMuted") ?? color.textMuted },
  onAccent: { enumerable: true, get: () => themeColorOverride("onAccent") ?? color.onAccent },
  selectedFill: { enumerable: true, get: () => themeColorOverride("selectedFill") ?? color.accent },
  selectedText: { enumerable: true, get: () => themeColorOverride("selectedText") ?? themedColor.textPrimary },
  focusFill: { enumerable: true, get: () => themeColorOverride("focusFill") ?? themedColor.selectedFill },
}) as Omit<typeof color, "surface" | "surfaceRaised" | "hairline" | "textPrimary" | "textMuted" | "onAccent"> & {
  readonly surface: string;
  readonly surfaceRaised: string;
  readonly hairline: string;
  readonly outline: string;
  readonly textPrimary: string;
  readonly textMuted: string;
  readonly onAccent: string;
  readonly selectedFill: string;
  readonly selectedText: string;
  readonly focusFill: string;
};

const themedRadius = {
  get sm(): number {
    return themeRadiusOverride("sm") ?? radius.sm;
  },
  get md(): number {
    return themeRadiusOverride("md") ?? radius.md;
  },
  get lg(): number {
    return themeRadiusOverride("lg") ?? radius.lg;
  },
};
// Every radius names what it is for, so a theme can give each kind of piece one shape:
// - control: something pressed that holds one line (button, segmented option, tab, dropdown). A theme may make it a
//   pill with --pdc-theme-radius-control; Panel's own is `sm`.
// - track(inset): the rail holding controls side by side, concentric with them (the control's radius plus the gap).
// - chip: a tag or badge that is read, not pressed: always a pill.
// - container: a card, or a row that holds more than one line.
// - inset: anything inside a container, so the corners stay concentric.
// - round: knobs, avatars and dots.
const shape = {
  get control(): number {
    return themeRadiusOverride("control") ?? themedRadius.sm;
  },
  track(inset: number): number {
    return shape.control + inset;
  },
  chip: 999,
  get container(): number {
    return themedRadius.md;
  },
  get inset(): number {
    return themedRadius.sm;
  },
  round: "50%",
};
// `section` = the breathing gap BETWEEN stacked cards laid out in a flex column
// (shell chrome, settings rows). A touch more than `md` so containers read as
// separate, not glued. `card` = the bottom margin of a card that sits in its own
// PanelSectionRow (Decky adds a little vertical room; this makes cards breathe).
// Every card uses this ONE value so section gaps can't drift apart.
const space = { xs: 4, sm: 8, md: 12, lg: 18, section: 14, card: 6 } as const;
const font = {
  get caption(): number { return themeSizeOverride("fontCaption") ?? 11; },
  get body(): number { return themeSizeOverride("fontBody") ?? 13; },
  get value(): number { return themeSizeOverride("fontValue") ?? 28; },
};

// Palette of the full-screen editor, as CSS values read where it is painted (Big Picture's window):
// the active theme's --pdc-theme-* tokens, then Steam's own Big Picture palette.
const tok = (name: string, fallback: string) => `var(--pdc-theme-${name}, ${fallback})`;
/**
 * A size grown with the full-screen editor's frame (`--pdc-editor-scale`, 1 elsewhere). Only Steam's fallbacks grow: a
 * theme that publishes a size has already scaled it to the screen, as it does the frame's geometry.
 */
const scaled = (size: string) => `calc(${size} * var(--pdc-editor-scale, 1))`;
const steam = (name: string, hex: string) => `var(--color-${name}, ${hex})`;
const editorVars = {
  surface: tok("surface", steam("greyneutral-2", "#0e141b")),
  surfaceRaised: tok("surface-raised", steam("greyneutral-6", "#23262e")),
  hairline: tok("hairline", steam("greyneutral-7", "#2d323d")),
  text: tok("text", steam("slate-12", "#edeef0")),
  textMuted: tok("text-muted", steam("greyneutral-11", "#8b929a")),
  // Steam's own focused DialogButton: a white fill with dark text; the text pairs with the fill, not with the theme's text colour.
  focusText: `var(--pdc-theme-focus-text, ${steam("greyneutral-6", "#23262e")})`,
  focusFill: tok("focus-fill", "white"),
  /** The stage's own focus line, drawn on it instead of Steam's ring, which some themes shift off the stage. */
  stageFocus: tok("editor-stage-focus", "white"),
  onAccent: tok("on-accent", steam("greyneutral-1", "#060a0e")),
  radiusSm: tok("radius-sm", "var(--radius-sm, 2px)"),
  radiusMd: tok("radius-md", "var(--radius-md, 4px)"),
  radiusLg: tok("radius-lg", "var(--radius-lg, 8px)"),
  fontCaption: tok("font-caption", scaled("12px")),
  fontBody: tok("font-body", scaled("14px")),
  fontTitle: `min(${tok("font-value", scaled("22px"))}, ${scaled("26px")})`,
  /** The editor's own name in its header: a theme with a display size sets it, Steam keeps the title size. */
  fontHeader: tok("editor-font-header", `min(${tok("font-value", scaled("22px"))}, ${scaled("22px")})`),
  labelColor: tok("label-color", tok("text-muted", steam("greyneutral-11", "#8b929a"))),
  /**
   * Frame geometry of the full-screen editor. The fallback is the size measured for Steam (compact or wide frame);
   * a theme with its own scale (margins, header, footer, tab and row heights) publishes these on `[data-pdc-editor]`.
   */
  frame(m: { topBar: number; hintBar: number; inspector: number; row: number }) {
    return {
      gutter: tok("editor-gutter", "12px"),
      topBar: tok("editor-top-bar", `${m.topBar}px`),
      hintBar: tok("editor-hint-bar", `${m.hintBar}px`),
      inspector: tok("editor-inspector", `${m.inspector}px`),
      tab: tok("editor-tab", `${m.row}px`),
      row: tok("editor-row", `${m.row}px`),
      /** Side padding of a row's content: a theme with a larger scale gives its text room inside the focus. */
      rowPad: tok("editor-row-pad", `${space.md}px`),
      /** Room a scrolling column keeps around its controls, so a theme's focus ring drawn outside them is never clipped. */
      focusRoom: tok("editor-focus-room", `${space.xs}px`),
      stroke: tok("stroke", "2px"),
    };
  },
  get selectedFill(): string {
    return tok("selected-fill", `rgba(${tok("accent", currentAccentRgb())}, 0.16)`);
  },
  selectedText: tok("selected-text", tok("text", steam("slate-12", "#edeef0"))),
  get accent(): string {
    return `rgb(${tok("accent", currentAccentRgb())})`;
  },
  accentAlpha(alpha: number): string {
    return `rgba(${tok("accent", currentAccentRgb())}, ${alpha})`;
  },
  sectionLabel: {
    fontSize: tok("font-caption", scaled("12px")),
    color: tok("label-color", tok("text-muted", steam("greyneutral-11", "#8b929a"))),
    textTransform: "var(--pdc-theme-label-transform, uppercase)",
    letterSpacing: 0.5,
  } as CSSProperties,
  /** A fixed size (an icon's) that grows with the full-screen editor's text. */
  px(size: number): string {
    return scaled(`${size}px`);
  },
  /** A font size a few pixels off the themed one; the pixels grow with the full-screen editor's text. */
  plus(size: string, px: number): string {
    return `calc(${size} + ${scaled(`${px}px`)})`;
  },
};

const HUE_WHEEL = "conic-gradient(#ff5a6e,#ffd23c,#5ae66e,#3c78ff,#aa64ff,#ff5a6e)";

export const theme = {
  ev: editorVars,
  color: themedColor,
  radius: themedRadius,
  shape,
  space,
  font,
  get stroke(): number {
    return themeSizeOverride("stroke") ?? 1.5;
  },
  // Signature raised-surface style (bg + radius + hairline). Add padding per use.
  card: {
    get borderRadius(): number {
      return themedRadius.md;
    },
    get background(): string {
      return themedColor.surfaceRaised;
    },
    get boxShadow(): string {
      return `inset 0 0 0 1px ${themedColor.outline}`;
    },
  },
  // Equal-width tile inside a card (fan chip, temp stat) — hairline-outlined,
  // shares one definition so side-by-side tiles can't drift apart.
  tile: {
    flex: "1 1 0",
    minWidth: 0,
    padding: space.sm,
    get borderRadius(): number {
      return themedRadius.sm;
    },
    get boxShadow(): string {
      return `inset 0 0 0 1px ${themedColor.outline}`;
    },
  },
  inGameBadge: {
    surface: "#15181e",
    text: "#eef1f5",
    detail: "#9aa3ae",
    warn: "#ffbe63",
    radius: radius.sm,
    transition: "opacity 320ms ease, transform 420ms cubic-bezier(.2,.8,.2,1)",
  },
  // The JSAUX PIXEL LED matrix as drawn in the Accessories editors: the dark face, an unlit
  // LED, the edit cursor, the magnetic snap guide and the swatches of the panel's own colour
  // themes (they mirror the backend palettes, so they don't follow the accent).
  pixel: {
    face: "#0a090b",
    offLed: "rgb(30,26,30)",
    cursor: "#ffffff",
    guide: "#40dcff",
    onSwatch: "#140f1e",
    shadow: "0 12px 40px rgba(0,0,0,0.5)",
    swatch: {
      aurora: "linear-gradient(90deg,#b078ff,#40dcff)",
      sunset: "linear-gradient(90deg,#ff963c,#ff4678)",
      mint: "linear-gradient(90deg,#5af0aa,#3caaff)",
      mono: "linear-gradient(90deg,#ebe8fa,#c8c4e1)",
      ledbar: "linear-gradient(90deg,#ff71ce,#01cdfe)",
      original: HUE_WHEEL,
    } as Record<string, string>,
  },
  // The JSAUX E-INK faceplate as previewed in Accessories: warm paper, soft black ink and the
  // bezel around the 648x480 panel (they mirror the e-paper, so they don't follow the accent).
  eink: {
    paper: [233, 231, 224] as const,
    ink: [28, 28, 30] as const,
    bezel: "#121214",
    shadow: "0 10px 28px rgba(0,0,0,0.45)",
  },
  // The card at the top of each faceplate's page (src/accessories/Hero.tsx), shared by both panels.
  accessory: {
    // A getter: the glow follows the accent and the theme's surfaces while the menu is open.
    get glow(): string {
      return `radial-gradient(120% 80% at 50% 0%, rgba(${themedColor.accentRgb},0.14), ${themedColor.surfaceRaised} 60%)`;
    },
    /** The badge that says the page is the one on the plate, and the one that says it is a preview. */
    badgeOn: "rgba(126,224,160,0.92)",
    badgeText: "#08110c",
    /** The Show button once there is nothing left to send, and the idle half of a row of choices. */
    done: "rgba(255,255,255,0.06)",
    /** Under a swatch the gamepad is sitting on. */
    focus: "rgba(255,255,255,0.08)",
    /** The dark heart of the picture on a tile that acts instead of showing a page. */
    actionArt: "#0a090b",
  },
  // Shared by the full-screen editors (src/components/editor).
  editor: {
    customSwatch: HUE_WHEEL,
    scrim: "rgba(0,0,0,0.66)",
    /** The side panel folding away and back: it slides while the stage grows or shrinks to its new box. */
    fold: { ms: 240, ease: "cubic-bezier(.2,.8,.2,1)" },
    stageShadow: "0 10px 30px rgba(0,0,0,0.5)",
    // Frame widths (CSS px) the `compact` (Steam Deck) and `wide` (Steam Machine) sizes are drawn for; the
    // full-screen editors size their controls between them (`editorMetrics`). From `wideFrom` the sheets widen.
    compactWidth: 854,
    wideWidth: 1498,
    wideFrom: 1200,
    compact: { wide: false, topBar: 40, hintBar: 24, stageFooter: 40, inspector: 248, iconW: 40, iconH: 34, row: 36, body: 13, caption: 11, title: 17 },
    wide: { wide: true, topBar: 52, hintBar: 30, stageFooter: 48, inspector: 300, iconW: 48, iconH: 42, row: 44, body: 15, caption: 13, title: 21 },
  },
  // Muted uppercase caption used as a section heading inside the full-screen
  // modals (Customize, Glossary). Shared so the treatment stays consistent.
  sectionLabel: {
    get fontSize(): number { return font.caption; },
    get color(): string {
      return themedColor.textMuted;
    },
    get textTransform(): string {
      return themeLabelTransform() ?? "uppercase";
    },
    get letterSpacing(): number {
      return (themeLabelTransform() ?? "uppercase") === "uppercase" ? 0.5 : 0;
    },
  },
} as const;

/** A module-level style object that follows the live accent and theme tokens: rebuilt when
 *  either changes. Its keys are fixed by the first build; each one reads the live value. */
export function themed<T extends object>(build: () => T): T {
  let key = "";
  let value = build();
  const live = () => {
    const next = `${getAccentId()}|${getThemeTokensVersion()}`;
    if (next !== key) {
      key = next;
      value = build();
    }
    return value;
  };
  const object = {} as T;
  for (const prop of Reflect.ownKeys(value)) {
    Object.defineProperty(object, prop, { enumerable: true, get: () => Reflect.get(live(), prop) });
  }
  return object;
}
