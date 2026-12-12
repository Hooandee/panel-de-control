export interface FrameGenSnapshot {
  appid: number;
  observed_at: number;
  engine: string;
  label: string;
  installed: string | null;
  available: string | null;
  phase: "checking" | "updating" | null;
  message: string | null;
  foreign_notice: boolean;
  anr_offered: boolean;
}

let snapshot: FrameGenSnapshot | null = null;

export function publishFrameGenRow(next: Omit<FrameGenSnapshot, "observed_at">) {
  snapshot = { ...next, observed_at: Math.floor(Date.now() / 1000) };
}

export function readFrameGenContext() {
  return snapshot ? { frame_gen_row: snapshot } : {};
}

export function clearFrameGenRow(appid: number) {
  if (snapshot?.appid === appid) snapshot = null;
}
