import { recordUiEvent } from "../../system/uiEvents";

/** HUD v2 events in Panel's diary (source `ui`, area `hud`); fields are fixed ids and numbers, never user text. */
export function hudEvent(action: string, fields: Record<string, unknown> = {}): void {
  recordUiEvent("hud", `v2_${action}`, fields);
}

export function hudFailed(action: string, error: unknown): void {
  console.warn(`[hud:${action}]`, error);
  recordUiEvent("hud", `v2_${action}`, { error: error instanceof Error ? error.name : typeof error }, false);
}
