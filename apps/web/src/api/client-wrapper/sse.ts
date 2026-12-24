import type { RunEvent } from "./types";

/**
 * Pure event-reconciliation helper.
 * Deduplicates by monotonic `seq`, sorts ascending, and detects sequence gaps.
 */
export function mergeRunEvents(
  existing: RunEvent[],
  incoming: RunEvent[],
): { events: RunEvent[]; lastSeq: number; hasGap: boolean } {
  const bySeq = new Map<number, RunEvent>();
  for (const ev of existing) {
    bySeq.set(ev.seq, ev);
  }
  for (const ev of incoming) {
    if (!bySeq.has(ev.seq)) {
      bySeq.set(ev.seq, ev);
    }
  }
  const events = Array.from(bySeq.values()).sort((a, b) => a.seq - b.seq);
  let hasGap = false;
  for (let i = 1; i < events.length; i += 1) {
    if (events[i].seq !== events[i - 1].seq + 1) {
      hasGap = true;
      break;
    }
  }
  const lastSeq = events.length > 0 ? events[events.length - 1].seq : 0;
  return { events, lastSeq, hasGap };
}

/** Parse one complete SSE frame (`id`, `event`, `data`) into a RunEvent. */
export function parseSseBlock(block: string): RunEvent | null {
  const lines = block.split(/\r?\n/);
  const dataLines: string[] = [];
  for (const line of lines) {
    if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trimStart());
    }
  }
  if (dataLines.length === 0) return null;
  try {
    const parsed = JSON.parse(dataLines.join("\n")) as Partial<RunEvent>;
    if (
      typeof parsed.run_id === "string" &&
      typeof parsed.seq === "number" &&
      typeof parsed.event_type === "string" &&
      typeof parsed.committed_at === "string"
    ) {
      return {
        run_id: parsed.run_id,
        seq: parsed.seq,
        event_type: parsed.event_type,
        committed_at: parsed.committed_at,
        payload: parsed.payload ?? {},
      };
    }
  } catch {
    return null;
  }
  return null;
}

export interface StreamOptions {
  runId: string;
  afterSeq: number;
  signal: AbortSignal;
  onEvent: (event: RunEvent) => void;
  onStateChange?: (state: "connecting" | "open" | "closed" | "error") => void;
}

/**
 * Subscribe to the backend SSE stream using `Last-Event-ID` and `after` cursor.
 * Uses fetch streaming so custom headers (`Last-Event-ID`) are sent reliably.
 */
export async function streamRunEvents({
  runId,
  afterSeq,
  signal,
  onEvent,
  onStateChange,
}: StreamOptions): Promise<void> {
  onStateChange?.("connecting");
  const url = `/api/v1/runs/${encodeURIComponent(runId)}/stream?after=${encodeURIComponent(String(afterSeq))}`;
  let response: Response;
  try {
    response = await fetch(url, {
      method: "GET",
      headers: {
        Accept: "text/event-stream",
        "Last-Event-ID": String(afterSeq),
      },
      signal,
      cache: "no-store",
    });
  } catch (err) {
    if ((err instanceof DOMException && err.name === "AbortError") || signal?.aborted) {
      return;
    }
    onStateChange?.("error");
    return;
  }
  if (!response.ok || !response.body) {
    onStateChange?.("error");
    return;
  }
  onStateChange?.("open");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split(/\r?\n\r?\n/);
      buffer = blocks.pop() ?? "";
      for (const block of blocks) {
        const ev = parseSseBlock(block);
        if (ev) onEvent(ev);
      }
    }
    if (buffer.trim()) {
      const ev = parseSseBlock(buffer);
      if (ev) onEvent(ev);
    }
    onStateChange?.("closed");
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      return;
    }
    onStateChange?.("error");
  }
}
