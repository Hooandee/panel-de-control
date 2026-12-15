import { DEFAULT_GALLERY } from "./gallery";
import type { HudLayout, HudSettings } from "./types";

/** What the editor changes: the design and the refresh rate, which is a setting of its own. */
export interface Draft { layout: HudLayout; rateHz: number }

/** The settings with the draft written in; `activate` also makes it the design in use. */
export function withDraft(settings: HudSettings, draft: Draft, activate: boolean): HudSettings {
  return {
    ...settings,
    rateHz: draft.rateHz,
    layouts: { ...settings.layouts, [draft.layout.id]: draft.layout },
    ...(activate ? { active: draft.layout.id } : {}),
  };
}

/** Takes back a design the editor created: it goes away and the one in use before stays in use. */
export function withoutCreated(settings: HudSettings, id: string, previousActive: string): HudSettings {
  const layouts = { ...settings.layouts };
  delete layouts[id];
  const active = settings.active === id ? previousActive : settings.active;
  return { ...settings, layouts, active: active === id ? `gallery:${DEFAULT_GALLERY}` : active };
}
