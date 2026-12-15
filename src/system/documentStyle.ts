/** One `<style>` per document under `id`, kept at `css`: the panel, each modal and Steam's main window are separate documents. */
export function ensureDocumentStyle(doc: Document, id: string, css: string): void {
  const current = doc.getElementById(id);
  if (current) {
    if (current.textContent !== css) current.textContent = css;
    return;
  }
  const style = doc.createElement("style");
  style.id = id;
  style.textContent = css;
  doc.head.appendChild(style);
}
