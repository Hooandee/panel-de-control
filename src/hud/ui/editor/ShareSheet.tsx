import { useMemo, useRef, useState } from "react";
import { Sheet, SheetActions, SheetButton } from "../../../components/editor";
import { useI18n } from "../../../i18n";
import { decodeLayout, encodeLayout } from "../../core/share";
import type { Capabilities, HudLayout } from "../../core/types";
import { TemplateThumb } from "../TemplateThumb";

export function ShareSheet({ layout, capabilities, onApply, onClose }: {
  layout: HudLayout;
  capabilities: Capabilities;
  onApply: (layout: HudLayout) => void;
  onClose: () => void;
}) {
  const { t, lang } = useI18n();
  const [code, setCode] = useState(() => encodeLayout(layout));
  const [paste, setPaste] = useState(false);
  const [status, setStatus] = useState<"copied" | "manual" | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const imported = useMemo(() => paste && code.trim() ? decodeLayout(code, layout.id) : null, [paste, code, layout.id]);
  const key = (part: string) => t(`hud2.editor.share.${part}`);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setStatus("copied");
    } catch {
      field.current?.focus();
      field.current?.select();
      setStatus("manual");
    }
  };
  return <Sheet title={key("title")} onClose={onClose} footer={
    <SheetActions>
      {paste ? <SheetButton label={key("apply")} tone="primary" disabled={!imported?.ok}
        onPress={() => { if (imported?.ok) { onApply({ ...imported.layout, name: layout.name }); onClose(); } }} />
        : <SheetButton label={key("copy")} tone="primary" onPress={() => void copy()} />}
      <SheetButton label={paste ? t("hud2.editor.cancel") : key("paste")} onPress={() => {
        if (paste) onClose();
        else { setPaste(true); setCode(""); setStatus(null); field.current?.focus(); }
      }} />
    </SheetActions>
  }>
    <textarea ref={field} aria-label={key("field")} placeholder={paste ? key("pasteHint") : undefined}
      className="DialogInput" rows={3} maxLength={24001} value={code} readOnly={!paste} onChange={(event) => setCode(event.target.value)} />
    {status && <span role="status">{key(status)}</span>}
    {imported && (imported.ok ? <>
      <span>{key("preview")}</span>
      <TemplateThumb layout={imported.layout} width={280} height={132} locale={lang} capabilities={capabilities} />
      <span>{key("applyDesc")}</span>
    </> : <span role="status">{key(`error.${imported.reason}`)}</span>)}
  </Sheet>;
}
