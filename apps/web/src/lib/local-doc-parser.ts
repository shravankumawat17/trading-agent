export interface AttachedLocalDoc {
  id: string;
  name: string;
  sizeBytes: number;
  mimeType: string;
  extractedText: string;
  previewNote: string;
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function extractReadablePdfText(buffer: ArrayBuffer): { text: string; pageEstimate: number } {
  const bytes = new Uint8Array(buffer);
  const decoder = new TextDecoder("latin1");
  const raw = decoder.decode(bytes);

  const pageMatches = raw.match(/\/Type\s*\/Page\b/g);
  const pageEstimate = pageMatches ? pageMatches.length : 1;

  // Extract parenthesized literal strings inside PDF text objects
  const chunks: string[] = [];
  const tjMatches = raw.matchAll(/\(([^()\\]{3,200})\)\s*Tj/g);
  for (const m of tjMatches) {
    const clean = m[1].replace(/[^\x20-\x7E\n]/g, " ").trim();
    if (clean.length >= 3) chunks.push(clean);
    if (chunks.length >= 120) break;
  }

  const text = chunks.join(" ").replace(/\s+/g, " ").trim().slice(0, 3000);
  return { text, pageEstimate };
}

export async function parseLocalDocument(file: File): Promise<AttachedLocalDoc> {
  const id = `doc-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
  const lower = file.name.toLowerCase();

  if (lower.endsWith(".pdf") || file.type === "application/pdf") {
    const buffer = await file.arrayBuffer();
    const { text, pageEstimate } = extractReadablePdfText(buffer);
    return {
      id,
      name: file.name,
      sizeBytes: file.size,
      mimeType: file.type || "application/pdf",
      extractedText: text,
      previewNote: text
        ? `${pageEstimate} ${pageEstimate === 1 ? "page" : "pages"} · text extracted locally`
        : `${pageEstimate} ${pageEstimate === 1 ? "page" : "pages"} · PDF attached locally`,
    };
  }

  const rawText = await file.text();
  const trimmed = rawText.slice(0, 4000).trim();
  const lines = trimmed ? trimmed.split(/\r?\n/).length : 0;

  return {
    id,
    name: file.name,
    sizeBytes: file.size,
    mimeType: file.type || "text/plain",
    extractedText: trimmed,
    previewNote: `${lines} ${lines === 1 ? "line" : "lines"} · ${formatFileSize(file.size)}`,
  };
}

export function buildPromptWithDocs(prompt: string, docs: AttachedLocalDoc[]): string {
  if (docs.length === 0) return prompt;
  const docContext = docs
    .map((d) => {
      const snippet = d.extractedText
        ? d.extractedText.slice(0, 1200)
        : `[Binary/scanned PDF attached: ${d.name} (${formatFileSize(d.sizeBytes)})]`;
      return `[Attached Document: ${d.name} — ${d.previewNote}]\n${snippet}`;
    })
    .join("\n\n");
  return `${prompt.trim()}\n\n---\nAttached Local Documents:\n${docContext}`;
}
