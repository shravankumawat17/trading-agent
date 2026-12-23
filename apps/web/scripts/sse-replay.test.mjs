import assert from "node:assert/strict";
import test from "node:test";
import { mergeRunEvents, parseSseBlock } from "../src/api/client-wrapper/sse.ts";

test("parseSseBlock parses valid RunEvent frame", () => {
  const frame = [
    "id: 2",
    "event: screen.completed",
    'data: {"run_id":"r1","seq":2,"event_type":"screen.completed","committed_at":"2026-12-21T10:00:00Z","payload":{"count":5}}',
  ].join("\n");
  const ev = parseSseBlock(frame);
  assert.ok(ev);
  assert.equal(ev.seq, 2);
  assert.equal(ev.event_type, "screen.completed");
  assert.deepEqual(ev.payload, { count: 5 });
});

test("mergeRunEvents deduplicates by seq and detects gaps", () => {
  const e1 = { run_id: "r1", seq: 1, event_type: "run.admitted", committed_at: "2026-12-21T10:00:00Z", payload: {} };
  const e3 = { run_id: "r1", seq: 3, event_type: "report.fixture_published", committed_at: "2026-12-21T10:00:00Z", payload: {} };
  const e2 = { run_id: "r1", seq: 2, event_type: "screen.completed", committed_at: "2026-12-21T10:00:00Z", payload: {} };

  const gapped = mergeRunEvents([e1], [e3, e1]);
  assert.equal(gapped.events.length, 2);
  assert.equal(gapped.hasGap, true);
  assert.equal(gapped.lastSeq, 3);

  const reconciled = mergeRunEvents(gapped.events, [e2, e3]);
  assert.equal(reconciled.events.length, 3);
  assert.equal(reconciled.hasGap, false);
  assert.deepEqual(
    reconciled.events.map((e) => e.seq),
    [1, 2, 3],
  );
});
