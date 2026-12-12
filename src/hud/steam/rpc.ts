import { addEventListener, callable, removeEventListener } from "@decky/api";

import type { PadAction } from "../../platform/inputShortcut";
import type { HudSettings, HudSnapshot, HudState } from "../core/types";
import type { StreamPort } from "./stream";

const getState = callable<[], HudState>("get_hud_v2_state");
const save = callable<[HudSettings], HudSettings>("set_hud_v2");
const watch = callable<[boolean, string[], number | null], boolean>("hud_v2_watch");

const recordPad = callable<[PadAction], string | null>("hud_v2_record_pad");

export const hudRpc = {
  getState, save, recordPad,
  onPadPreview(handler: (chord: string) => void) {
    const listener = addEventListener<[string]>("hud_v2_pad_preview", handler);
    return () => removeEventListener("hud_v2_pad_preview", listener);
  },
};

export const hudStreamPort: StreamPort = {
  listen(handler) {
    const listener = addEventListener<[HudSnapshot]>("hud_v2_snapshot", handler);
    return () => removeEventListener("hud_v2_snapshot", listener);
  },
  watch: (visible, metrics, appid) => watch(visible, metrics, appid),
};
