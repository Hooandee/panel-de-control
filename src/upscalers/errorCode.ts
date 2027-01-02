export function modErrorKey(code: string, source: "mod" | "eclipse" = "mod") {
  if (code === "game_running") return "up.engine.gameRunning";
  if (["busy", "updating", "watch_expired", "mod_launch_conflict"].includes(code)) return `up.error.${code}`;
  if (["mod_rar_unsupported", "mod_rar_original"].includes(code)) return `up.error.${code}`;
  if (source === "eclipse") return "up.eclipse.failed";
  if (["mod_unsafe_archive", "mod_too_large", "mod_too_many_files"].includes(code)) return "up.error.mod_unsafe";
  return ["mod_password", "mod_password_wrong", "mod_conflict", "mod_layout"].includes(code)
    ? `up.error.${code}` : "up.error.mod_unreadable";
}

// Decky raises backend errors with an empty message on some versions; the code
// then only survives as the last line of the Python traceback.
export function upscalerErrorCode(error: unknown): string {
  if (typeof error === "string") return error || "generic";
  const fields = error && typeof error === "object" ? error as Record<string, unknown> : {};
  const message = typeof fields.message === "string" ? fields.message.trim() : "";
  if (message) return message;
  for (const key of ["pythonTraceback", "stack"]) {
    const text = fields[key];
    const code = typeof text === "string" ? text.match(/Exception: ([a-z0-9_]+)\s*$/)?.[1] : undefined;
    if (code) return code;
  }
  return "generic";
}
