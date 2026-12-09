import { createContext, useContext, useEffect, useRef } from "react";

export interface EditorControls {
  /** Closes at once: after saving or showing on the panel. */
  close: () => void;
  /** Back / B: asks first when there are unsaved changes. */
  leave: () => void;
  /** Marks the editor as changed (B asks before leaving), or clean again when `dirty` is false. */
  markDirty: (dirty?: boolean) => void;
  /** While a guard is registered, B runs it instead of leaving (a sheet or a step closes itself). Returns the release. */
  pushBackGuard?: (guard: () => void) => () => void;
  /** A sheet is open over the editor: what is behind must not take the focus. */
  sheetOpen?: boolean;
}

export const EditorContext = createContext<EditorControls>({ close: () => {}, leave: () => {}, markDirty: () => {} });
export const useEditorControls = () => useContext(EditorContext);

/** While `active`, B runs `onBack` and leaves the editor alone. */
export function useBackGuard(active: boolean, onBack: () => void): void {
  const { pushBackGuard } = useEditorControls();
  const latest = useRef(onBack);
  latest.current = onBack;
  useEffect(() => (active ? pushBackGuard?.(() => latest.current()) : undefined), [active, pushBackGuard]);
}
