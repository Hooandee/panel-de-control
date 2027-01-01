export interface SaveState {
  loaded: boolean;
  malformed: boolean;
  dirty: boolean;
  /** What was typed isn't a value: written, the options could not be read back. */
  invalid?: boolean;
  preview: string;
}

/** The string to persist for the current edit, or null when nothing needs saving. */
export function pendingSave({ loaded, malformed, dirty, invalid, preview }: SaveState): string | null {
  if (!loaded || malformed || !dirty || invalid) return null;
  return preview;
}
