"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { parseApiError } from "@/api/client-wrapper/errors";
import { mergeRunEvents, streamRunEvents } from "@/api/client-wrapper/sse";
import type { EvidenceRef, ResearchReport, Run, RunEvent } from "@/api/client-wrapper/types";
import { Badge } from "@/components/ui/Badge";
import {
  candidateStatusMeta,
  formatInr,
  formatTimestamp,
  runStatusMeta,
  STAGE_ORDER,
} from "@/lib/format";

export function RunReportView({ sessionId, runId }: { sessionId: string; runId: string }) {
  const [run, setRun] = useState<Run | null>(null);
  const [report, setReport] = useState<ResearchReport | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [streamState, setStreamState] = useState<"connecting" | "open" | "closed" | "error">("connecting");
  const [hasGap, setHasGap] = useState(false);
  const [commandNote, setCommandNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [evidence, setEvidence] = useState<EvidenceRef | null>(null);
  const [evidenceError, setEvidenceError] = useState<string | null>(null);

  const loadSnapshot = useCallback(async () => {
    const client = createApiClient();
    const [runRes, evRes, repRes] = await Promise.all([
      client.GET("/api/v1/runs/{run_id}", { params: { path: { run_id: runId } } }),
      client.GET("/api/v1/runs/{run_id}/events", {
        params: { path: { run_id: runId }, query: { after: 0 } },
      }),
      client.GET("/api/v1/runs/{run_id}/reports/{version}", {
        params: { path: { run_id: runId, version: 1 } },
      }),
    ]);

    if (!runRes.data) {
      const parsed = parseApiError(runRes.error, runRes.response?.status ?? 0);
      setError(`${parsed.code}: ${parsed.message}`);
      return;
    }
    setRun(runRes.data);
    if (evRes.data) {
      setEvents((prev) => {
        const merged = mergeRunEvents(prev, evRes.data?.items ?? []);
        setHasGap(merged.hasGap);
        return merged.events;
      });
    }
    if (repRes.data) {
      setReport(repRes.data);
    }
  }, [runId]);

  useEffect(() => {
    loadSnapshot();
  }, [loadSnapshot]);

  useEffect(() => {
    const controller = new AbortController();
    streamRunEvents({
      runId,
      afterSeq: 0,
      signal: controller.signal,
      onStateChange: setStreamState,
      onEvent: (incoming) => {
        setEvents((prev) => {
          const merged = mergeRunEvents(prev, [incoming]);
          setHasGap(merged.hasGap);
          return merged.events;
        });
      },
    });
    return () => controller.abort();
  }, [runId]);

  const sendCommand = async (action: "pause" | "resume" | "cancel") => {
    if (!run) return;
    setCommandNote(null);
    const client = createApiClient();
    const path =
      action === "pause"
        ? "/api/v1/runs/{run_id}/pause"
        : action === "resume"
          ? "/api/v1/runs/{run_id}/resume"
          : "/api/v1/runs/{run_id}/cancel";
    const res = await client.POST(path, {
      params: { path: { run_id: run.id } },
      body: { expected_version: run.version },
    });
    if (res.data) {
      setRun(res.data);
      setCommandNote(`Command ${action} accepted (version ${res.data.version}).`);
    } else {
      const parsed = parseApiError(res.error, res.response?.status ?? 0);
      setCommandNote(`${parsed.code}: ${parsed.message}`);
    }
  };

  const inspectEvidence = async (evidenceId: string) => {
    setEvidence(null);
    setEvidenceError(null);
    const client = createApiClient();
    const res = await client.GET("/api/v1/evidence/{evidence_id}", {
      params: { path: { evidence_id: evidenceId } },
    });
    if (res.data) {
      setEvidence(res.data);
    } else {
      const parsed = parseApiError(res.error, res.response?.status ?? 0);
      setEvidenceError(`${parsed.code}: ${parsed.message}`);
    }
  };

  if (error) {
    return (
      <div className="banner banner-negative" role="alert">
        <strong>Unable to load research run</strong>
        <span>{error}</span>
      </div>
    );
  }

  if (!run) {
    return (
      <div className="card">
        <p className="muted">Loading run state and events...</p>
      </div>
    );
  }

  const meta = runStatusMeta(run.status);
  const currentStageIdx = STAGE_ORDER.indexOf(run.stage);
  const candidates = report?.candidates ?? [];
  const eligibleCount = candidates.filter((c) => c.eligible).length;
  const allocation = report?.allocation;

  return (
    <div className="stack">
      <div className="row-between">
        <div>
          <p className="small muted">
            <Link href={`/sessions/${encodeURIComponent(sessionId)}`}>Session</Link> / Run{" "}
            <span className="mono">{run.id.slice(0, 8)}</span>
          </p>
          <h1>Research Run Report</h1>
        </div>
        <div className="row">
          <Badge label={meta.label} tone={meta.tone} />
          <Badge label={`Stage: ${run.stage}`} tone="info" />
          {run.synthetic && <Badge label="Synthetic Fixture" tone="warning" />}
        </div>
      </div>

      <div className={`banner banner-${meta.tone === "negative" ? "negative" : meta.tone === "warning" ? "warning" : meta.tone === "positive" ? "positive" : "info"}`}>
        <strong>
          {meta.label}
          {report ? ` · Outcome: ${report.outcome}` : ""}
        </strong>
        <span>{meta.description}</span>
        {report?.outcome === "NO_ELIGIBLE" && (
          <span>No instruments met the hard eligibility constraints for this request.</span>
        )}
        {report?.outcome === "NO_EDGE" && (
          <span>Eligible instruments were reviewed, but none demonstrated sufficient edge to allocate.</span>
        )}
      </div>

      {commandNote && (
        <div className="banner banner-info" role="status">
          <span>{commandNote}</span>
        </div>
      )}

      {hasGap && (
        <div className="banner banner-warning" role="alert">
          <strong>Event sequence gap detected</strong>
          <span>Use Replay Snapshot to reconcile missing sequence numbers from the backend.</span>
        </div>
      )}

      <div className="card stack">
        <div className="row-between">
          <h2>Pipeline Stages & Controls</h2>
          <div className="row">
            <button type="button" className="btn btn-sm" onClick={loadSnapshot}>
              Replay Snapshot
            </button>
            <button type="button" className="btn btn-sm" onClick={() => sendCommand("pause")}>
              Pause
            </button>
            <button type="button" className="btn btn-sm" onClick={() => sendCommand("resume")}>
              Resume
            </button>
            <button type="button" className="btn btn-sm btn-danger" onClick={() => sendCommand("cancel")}>
              Cancel
            </button>
          </div>
        </div>
        <ol className="stage-track" aria-label="Research pipeline stages" style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {STAGE_ORDER.map((stage, idx) => (
            <li
              key={stage}
              className={`stage-pill ${idx < currentStageIdx ? "done" : idx === currentStageIdx ? "current" : ""}`}
            >
              {stage}
            </li>
          ))}
        </ol>
      </div>

      <div className="grid-4">
        <div className="kpi">
          <span className="kpi-label">Capital</span>
          <span className="kpi-value">{formatInr(run.request.capital_inr)}</span>
        </div>
        <div className="kpi">
          <span className="kpi-label">Screened Universe</span>
          <span className="kpi-value">{candidates.length}</span>
        </div>
        <div className="kpi">
          <span className="kpi-label">Eligible</span>
          <span className="kpi-value">{eligibleCount}</span>
        </div>
        <div className="kpi">
          <span className="kpi-label">Residual Cash</span>
          <span className="kpi-value">{allocation ? formatInr(allocation.cash_left_inr) : "—"}</span>
        </div>
      </div>

      <div className="card stack">
        <div className="row-between">
          <h2>Candidate Disposition & Comparison</h2>
          <span className="small muted">As of: {formatTimestamp(report?.as_of ?? run.request.as_of)}</span>
        </div>
        <div className="table-wrap">
          <table>
            <caption className="sr-only">Candidate decisions for run {run.id}</caption>
            <thead>
              <tr>
                <th>Instrument</th>
                <th>Status</th>
                <th>Reason Code</th>
                <th className="num">Price / NAV</th>
                <th>Evidence</th>
                <th>Workspace</th>
              </tr>
            </thead>
            <tbody>
              {candidates.length === 0 ? (
                <tr>
                  <td colSpan={6} className="muted">
                    No candidates returned in this report.
                  </td>
                </tr>
              ) : (
                candidates.map((c) => {
                  const s = candidateStatusMeta(c.status);
                  return (
                    <tr key={c.instrument_id}>
                      <td className="mono">{c.instrument_id}</td>
                      <td>
                        <Badge label={s.label} tone={s.tone} />
                      </td>
                      <td className="mono small">{c.reason_code}</td>
                      <td className="num">{formatInr(c.price_inr)}</td>
                      <td>
                        {(c.evidence_ids ?? []).map((eid) => (
                          <button
                            key={eid}
                            type="button"
                            className="btn btn-sm"
                            onClick={() => inspectEvidence(eid)}
                          >
                            {eid}
                          </button>
                        ))}
                      </td>
                      <td>
                        <Link
                          href={`/assets/${encodeURIComponent(c.instrument_id)}?runId=${encodeURIComponent(run.id)}`}
                        >
                          Open
                        </Link>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {evidence && (
        <section className="card stack" aria-label="Evidence details">
          <div className="row-between">
            <h3>Evidence: {evidence.evidence_id}</h3>
            <button type="button" className="btn btn-sm" onClick={() => setEvidence(null)}>
              Close
            </button>
          </div>
          <div className="grid-2 small">
            <div>
              <strong>Source ID:</strong> <span className="mono">{evidence.source_id}</span>
            </div>
            <div>
              <strong>Instrument:</strong> <span className="mono">{evidence.instrument_id ?? "—"}</span>
            </div>
            <div>
              <strong>Locator:</strong> {evidence.locator}
            </div>
            <div>
              <strong>Retrieved:</strong> {formatTimestamp(evidence.retrieved_at)}
            </div>
            <div style={{ gridColumn: "1 / -1" }}>
              <strong>Digest:</strong> <span className="mono">{evidence.digest}</span>
            </div>
          </div>
        </section>
      )}
      {evidenceError && (
        <div className="banner banner-negative" role="alert">
          <span>{evidenceError}</span>
        </div>
      )}

      {allocation && (
        <div className="card stack">
          <div className="row-between">
            <h2>Allocation Breakdown</h2>
            <span className="small muted">Method: {allocation.method}</span>
          </div>
          <div className="table-wrap">
            <table>
              <caption className="sr-only">Allocation positions</caption>
              <thead>
                <tr>
                  <th>Instrument</th>
                  <th className="num">Quantity</th>
                  <th className="num">Price (INR)</th>
                  <th className="num">Cost (INR)</th>
                  <th className="num">Fees (INR)</th>
                </tr>
              </thead>
              <tbody>
                {allocation.positions.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="muted">
                      No positions allocated. Full capital remains in cash.
                    </td>
                  </tr>
                ) : (
                  allocation.positions.map((pos) => (
                    <tr key={pos.instrument_id}>
                      <td className="mono">{pos.instrument_id}</td>
                      <td className="num">{pos.quantity}</td>
                      <td className="num">{formatInr(pos.price_inr)}</td>
                      <td className="num">{formatInr(pos.cost_inr)}</td>
                      <td className="num">{formatInr(pos.fees_inr)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          <p className="small muted">
            Capital: {formatInr(allocation.capital_inr)} · Residual cash: {formatInr(allocation.cash_left_inr)}
          </p>
        </div>
      )}

      <div className="grid-2">
        <div className="card stack">
          <div className="row-between">
            <h2>Event Log (SSE Replay)</h2>
            <Badge label={`Stream: ${streamState}`} tone={streamState === "open" ? "positive" : "neutral"} />
          </div>
          <ul className="event-list">
            {events.length === 0 ? (
              <li className="muted small">No committed events yet.</li>
            ) : (
              events.map((ev) => (
                <li key={ev.seq} className="event-item">
                  <span className="event-seq">#{ev.seq}</span>
                  <div>
                    <strong>{ev.event_type}</strong>
                    <div className="muted mono small">{JSON.stringify(ev.payload)}</div>
                  </div>
                  <span className="muted small">{formatTimestamp(ev.committed_at)}</span>
                </li>
              ))
            )}
          </ul>
        </div>

        <div className="card stack">
          <h2>Subagent Obligations & Limitations</h2>
          <div className="banner banner-info">
            <strong>Subagent cards unavailable in G0 fixture</strong>
            <span>
              The G0 contract does not yet expose individual delegated subagent attempt records. CORE C2 will add
              durable subagent status and fan-in endpoints.
            </span>
          </div>
          {(report?.limitations ?? []).map((note) => (
            <p key={note} className="small muted">
              • {note}
            </p>
          ))}
        </div>
      </div>
    </div>
  );
}
