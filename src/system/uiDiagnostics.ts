import { recordUiDiagnostic as recordUiDiagnosticRpc } from "../api";
import { analyticsConsent, trackProductEvent } from "./productAnalytics";
import contract from "../../shared/contracts/analytics/v1.json";

export type UiDiagnosticArea = "cleaner" | "proton" | "media" | "frontend" | "themes";

const PANEL_BUNDLE = /Panel(?:%20| )de(?:%20| )Control/;

export function recordUiDiagnostic(area: UiDiagnosticArea, code: string, detail = "", consent = analyticsConsent()): void {
  if (area === "themes" && code.startsWith("css_loader_")) {
    const slow = /^css_loader_(reset|set_theme_state|delete_theme|set_patch_of_theme)_(ok|error|late)_(5s|15s|30s|60s|90s)$/.exec(code);
    if (slow) trackProductEvent("slow_operation", `themes:${slow.slice(1).join(":")}`, consent);
  } else if (area !== "themes" || code === "backend_outdated" || code.includes("_error_")) {
    const reason = contract.values.issue_code.includes(code) ? code : "other";
    trackProductEvent("product_issue", `${area}:${reason}`, consent);
  }
  try {
    void Promise.resolve(recordUiDiagnosticRpc(area, code, detail)).catch(() => undefined);
  } catch {}
}

export function describeError(where: string, error: unknown): { code: string; detail: string } {
  const name = error instanceof Error ? error.name : typeof error;
  const code = name.replace(/([a-z0-9])([A-Z])/g, "$1_$2").replace(/[^a-zA-Z0-9_]/g, "_").toLowerCase().slice(0, 48) || "unknown";
  const message = error instanceof Error ? error.message : String(error);
  const stack = error instanceof Error && typeof error.stack === "string" ? error.stack : "";
  const frame = stack.split("\n").map((line) => line.trim()).find((line) => PANEL_BUNDLE.test(line)) ?? "";
  const location = frame.replace(/^at\s+/, "").replace(/\(?https?:\/\/[^)\s]*\/([^/)\s]+:\d+:\d+)\)?/, "$1");
  return { code: /^[a-z]/.test(code) ? code : `e_${code}`.slice(0, 48), detail: `${where}: ${message} ${location}`.trim() };
}

/** Steam and other plugins share this window: only errors from Panel's bundle count. */
export function startFrontendErrorReporting(target: Window): () => void {
  const report = (error: unknown, source: string) => {
    const stack = error instanceof Error && typeof error.stack === "string" ? error.stack : "";
    if (!PANEL_BUNDLE.test(stack) && !PANEL_BUNDLE.test(source)) return;
    const { code, detail } = describeError("async", error);
    recordUiDiagnostic("frontend", code, detail);
  };
  const onError = (event: ErrorEvent) => report(event.error ?? event.message, event.filename ?? "");
  const onRejection = (event: PromiseRejectionEvent) => report(event.reason, "");
  target.addEventListener("error", onError);
  target.addEventListener("unhandledrejection", onRejection);
  return () => {
    target.removeEventListener("error", onError);
    target.removeEventListener("unhandledrejection", onRejection);
  };
}
