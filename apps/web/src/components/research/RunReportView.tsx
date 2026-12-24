"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { parseApiError } from "@/api/client-wrapper/errors";
import { mergeRunEvents, streamRunEvents } from "@/api/client-wrapper/sse";
import type { EvidenceRef, ResearchReport, Run, RunEvent } from "@/api/client-wrapper/types";
import { Badge } from "@/components/ui/Badge";
import {
  IconFileText,
  IconPause,
  IconPlay,
  IconRefresh,
  IconSearch,
  IconStop,
  IconX,
} from "@/components/ui/Icons";
import { demoAdapter } from "@/lib/demo-adapter";
import { DEMO_OUTCOME_SCENARIOS, DEMO_SUBAGENT_SAMPLES } from "@/lib/demo-fixtures";
import {
  ASSET_TYPE_LABELS,
  STAGE_ORDER,
  candidateStatusMeta,
  formatInr,
  formatTimestamp,
  runStatusMeta,
} from "@/lib/format";
import { useWorkspace } from "@/lib/workspace-context";

type FilterStatus = "all" | "eligible" | "excluded" | "data_limited";

export function RunReportView({ sessionId, runId }: { sessionId: string; runId: string }) {
  const { mode } = useWorkspace();
  const [run, setRun] = useState<Run | null>(null);
  const [report, setReport] = useState<ResearchReport | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [hasGap, setHasGap] = useState(false);
  const [streamState, setStreamState] = useState<"idle" | "connecting" | "open" | "closed" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const [commandNote, setCommandNote] = useState<string | null>(null);
  const [commandBusy, setCommandBusy] = useState(false);
  const [selectedEvidence, setSelectedEvidence] = useState<EvidenceRef | null>(null);
  const [evidenceLoading, setEvidenceLoading] = useState(false);
  const [filterStatus, setFilterStatus] = useState<FilterStatus>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [previewScenario, setPreviewScenario] = useState("complete");
  const [liveTasks, setLiveTasks] = useState<
    Array<{ id: string; task_type: string; status: string; attempt_count: number; attempt_limit: number }>
  >([]);
  const lastSeqRef = useRef(0);

  const loadSnapshot = useCallback(async () => {
    setError(null);
    if (mode === "demo") {
      const r = demoAdapter.getRun(runId) ?? demoAdapter.getRun("00000000-0000-0000-0000-000000000002");
      if (!r) {
        setError("Run not found in local demo state.");
        return;
      }
      setRun(r);
      setReport(demoAdapter.getReport(r.id, r.version));
      const merged = mergeRunEvents([], demoAdapter.getEvents(r.id));
      setEvents(merged.events);
      setHasGap(merged.hasGap);
      lastSeqRef.current = merged.lastSeq;
      setStreamState("closed");
      return;
    }

    const client = createApiClient();
    try {
      const [runRes, eventsRes] = await Promise.all([
        client.GET("/api/v1/runs/{run_id}", { params: { path: { run_id: runId } } }),
        client.GET("/api/v1/runs/{run_id}/events", {
          params: { path: { run_id: runId }, query: { after: 0 } },
        }),
      ]);
      if (!runRes.data) {
        const parsed = parseApiError(runRes.error, runRes.response.status);
        setError(`${parsed.code}: ${parsed.message}`);
        return;
      }
      setRun(runRes.data);
      if (eventsRes.data) {
        const merged = mergeRunEvents([], eventsRes.data.items);
        setEvents(merged.events);
        setHasGap(merged.hasGap);
        lastSeqRef.current = merged.lastSeq;
      }
      if (runRes.data.status === "COMPLETE" || runRes.data.status === "PARTIAL") {
        const repRes = await client.GET("/api/v1/runs/{run_id}/reports/{version}", {
          params: { path: { run_id: runId, version: 1 } },
        });
        if (repRes.data) setReport(repRes.data);
      }
      const tRes = await fetch(`/api/v1/runs/${encodeURIComponent(runId)}/tasks`, { cache: "no-store" });
      if (tRes.ok) {
        const tJson = (await tRes.json()) as {
          items?: Array<{ id: string; task_type: string; status: string; attempt_count: number; attempt_limit: number }>;
        };
        setLiveTasks(tJson.items ?? []);
      }
    } catch (err) {
      const parsed = parseApiError(err, 0);
      setError(`${parsed.code}: ${parsed.message}`);
    }
  }, [mode, runId]);

  useEffect(() => {
    loadSnapshot();
  }, [loadSnapshot]);

  // Poll in live mode while run is queued/running so durable worker progress updates live.
  useEffect(() => {
    if (mode !== "live" || !run) return;
    if (run.status !== "QUEUED" && run.status !== "RUNNING") return;
    const timer = window.setInterval(() => {
      loadSnapshot();
    }, 1000);
    return () => window.clearInterval(timer);
  }, [mode, run, loadSnapshot]);

  useEffect(() => {
    if (mode !== "live") return;
    const ac = new AbortController();
    streamRunEvents({
      runId,
      afterSeq: lastSeqRef.current,
      signal: ac.signal,
      onStateChange: setStreamState,
      onEvent: (ev) => {
        setEvents((prev) => {
          const merged = mergeRunEvents(prev, [ev]);
          lastSeqRef.current = merged.lastSeq;
          setHasGap(merged.hasGap);
          return merged.events;
        });
      },
    });
    return () => ac.abort();
  }, [mode, runId]);

  const activeScenario = useMemo(
    () => DEMO_OUTCOME_SCENARIOS.find((s) => s.key === previewScenario) ?? DEMO_OUTCOME_SCENARIOS[0],
    [previewScenario],
  );

  const displayedStatus = run ? (mode === "demo" && previewScenario !== "complete" ? activeScenario.status : run.status) : "COMPLETE";
  const statusMeta = runStatusMeta(displayedStatus);
  const currentStageIndex = run ? STAGE_ORDER.indexOf(run.stage) : -1;

  const sendRunCommand = async (action: "pause" | "resume" | "cancel") => {
    setCommandBusy(true);
    setCommandNote(null);
    try {
      if (mode === "demo" && run) {
        const nextStatus = action === "pause" ? "PAUSED" : action === "resume" ? "RUNNING" : "CANCELLED";
        const updated = demoAdapter.transitionRunStatus(run.id, nextStatus, `run.${action}_demo`);
        if (updated) {
          setRun(updated);
          setPreviewScenario(action === "pause" ? "paused" : action === "cancel" ? "cancelled" : "complete");
          const merged = mergeRunEvents([], demoAdapter.getEvents(run.id));
          setEvents(merged.events);
          setHasGap(merged.hasGap);
          lastSeqRef.current = merged.lastSeq;
          setCommandNote(`Demo replay transitioned status to ${nextStatus} and appended seq:${merged.lastSeq}.`);
        }
        return;
      }

      const client = createApiClient();
      const body = { expected_version: run?.version ?? 1 };
      const res =
        action === "pause"
          ? await client.POST("/api/v1/runs/{run_id}/pause", { params: { path: { run_id: runId } }, body })
          : action === "resume"
            ? await client.POST("/api/v1/runs/{run_id}/resume", { params: { path: { run_id: runId } }, body })
            : await client.POST("/api/v1/runs/{run_id}/cancel", { params: { path: { run_id: runId } }, body });

      if (!res.data) {
        const parsed = parseApiError(res.error, res.response.status);
        setCommandNote(`${parsed.code} (HTTP ${parsed.status}): ${parsed.message}`);
        return;
      }
      setCommandNote(`Command "${action}" accepted.`);
      loadSnapshot();
    } catch (err) {
      const parsed = parseApiError(err, 0);
      setCommandNote(`${parsed.code}: ${parsed.message}`);
    } finally {
      setCommandBusy(false);
    }
  };

  const openEvidence = async (evidenceId: string) => {
    setEvidenceLoading(true);
    try {
      if (mode === "demo") {
        setSelectedEvidence(demoAdapter.getEvidence(evidenceId));
        return;
      }
      const client = createApiClient();
      const res = await client.GET("/api/v1/evidence/{evidence_id}", {
        params: { path: { evidence_id: evidenceId } },
      });
      if (res.data) setSelectedEvidence(res.data);
    } finally {
      setEvidenceLoading(false);
    }
  };

  const filteredCandidates = useMemo(() => {
    const list = report?.candidates ?? [];
    const q = searchQuery.trim().toLowerCase();
    return list.filter((c) => {
      if (filterStatus === "eligible" && !c.eligible) return false;
      if (filterStatus !== "all" && filterStatus !== "eligible" && c.status !== filterStatus) return false;
      if (q && !c.instrument_id.toLowerCase().includes(q) && !c.reason_code.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [report?.candidates, filterStatus, searchQuery]);

  const replayDuplicate = () => {
    const dup = events.find((e) => e.seq === 2) ?? events[0];
    if (!dup) return;
    const merged = mergeRunEvents(events, [dup]);
    setEvents(merged.events);
    setHasGap(merged.hasGap);
    setCommandNote(`Replayed duplicate seq:${dup.seq} — deduplicated cleanly (${merged.events.length} unique events).`);
  };

  const injectGap = () => {
    const gapEvent: RunEvent = {
      run_id: runId,
      seq: (lastSeqRef.current || 3) + 2,
      event_type: "demo.gap_probe",
      committed_at: new Date().toISOString(),
      payload: { synthetic_replay: true },
    };
    const merged = mergeRunEvents(events, [gapEvent]);
    setEvents(merged.events);
    setHasGap(merged.hasGap);
    lastSeqRef.current = merged.lastSeq;
    setCommandNote(`Injected seq:${gapEvent.seq} to demonstrate gap detection. Click "Reconcile snapshot" to recover.`);
  };

  const counts = useMemo(() => {
    const all = report?.candidates ?? [];
    return {
      all: all.length,
      eligible: all.filter((c) => c.eligible).length,
      excluded: all.filter((c) => c.status === "excluded").length,
      data_limited: all.filter((c) => c.status === "data_limited").length,
    };
  }, [report?.candidates]);

  if (error) {
    return (
      <div className="banner banner-negative" role="alert">
        <strong>Unable to load research run</strong>
        <span>{error}</span>
      </div>
    );
  }

  if (!run) {
    return <p className="muted">Loading research run…</p>;
  }

  const isActiveRun =
    run
      ? run.status === "QUEUED" ||
        run.status === "RUNNING" ||
        run.status === "WAITING_RETRY" ||
        run.status === "WAITING_INPUT" ||
        run.status === "PAUSING" ||
        run.status === "CANCELLING"
      : false;
  const isPausedRun = run ? run.status === "PAUSED" || run.status === "BUDGET_PAUSED" : false;

  const horizonLabel = run
    ? `${run.request.horizon.value} ${
        run.request.horizon.unit === "calendar_day"
          ? run.request.horizon.value === 1
            ? "calendar day"
            : "calendar days"
          : run.request.horizon.unit === "trading_session"
            ? run.request.horizon.value === 1
              ? "trading session"
              : "trading sessions"
            : run.request.horizon.value === 1
              ? run.request.horizon.unit
              : `${run.request.horizon.unit}s`
      }`
    : "";

  return (
    <div className="stack-lg">
      <div className="page-header">
        <div className="page-header-copy">
          <div className="row" style={{ gap: 10 }}>
            <h1>Research Run v{run.version}</h1>
            <Badge label={statusMeta.label} tone={statusMeta.tone} />
            {run.synthetic && (
              <Badge
                label={
                  report?.outcome === "RANKED"
                    ? "Live Data · Fake Model"
                    : "Synthetic Fixture"
                }
                tone="warning"
              />
            )}
            {report?.outcome === "RANKED" && <Badge label="Ranked Report" tone="positive" />}
          </div>
          <p className="small muted">
            {formatInr(run.request.capital_inr)} · {horizonLabel} ·{" "}
            {run.request.asset_types.map((t) => ASSET_TYPE_LABELS[t]).join(", ")} · Effective cutoff{" "}
            {formatTimestamp(report?.as_of ?? run.request.as_of)}
            {report?.requested_as_of && report.requested_as_of !== report.as_of
              ? ` (requested ${formatTimestamp(report.requested_as_of)})`
              : ""}
          </p>
        </div>
        <div className="page-actions">
          <Link href={`/sessions/${encodeURIComponent(sessionId)}`} className="btn btn-sm">
            Open Session Chat
          </Link>
          {isActiveRun && (
            <button type="button" className="btn btn-sm" onClick={() => sendRunCommand("pause")} disabled={commandBusy}>
              <IconPause size={13} />
              <span>Pause</span>
            </button>
          )}
          {isPausedRun && (
            <button type="button" className="btn btn-sm" onClick={() => sendRunCommand("resume")} disabled={commandBusy}>
              <IconPlay size={13} />
              <span>Resume</span>
            </button>
          )}
          {(isActiveRun || isPausedRun) && (
            <button
              type="button"
              className="btn btn-sm btn-danger"
              onClick={() => sendRunCommand("cancel")}
              disabled={commandBusy}
            >
              <IconStop size={13} />
              <span>Cancel</span>
            </button>
          )}
        </div>
      </div>

      <div
        className={`banner ${
          statusMeta.tone === "positive"
            ? "banner-positive"
            : statusMeta.tone === "negative"
              ? "banner-negative"
              : statusMeta.tone === "warning"
                ? "banner-warning"
                : "banner-info"
        }`}
      >
        <strong>
          {statusMeta.label}
          {activeScenario.outcome !== "FIXTURE" && mode === "demo" ? ` · Outcome: ${activeScenario.outcome}` : ""}
        </strong>
        <span>{mode === "demo" && previewScenario !== "complete" ? activeScenario.summary : statusMeta.description}</span>
      </div>

      {commandNote && (
        <div className="banner banner-info" role="status">
          <span>{commandNote}</span>
        </div>
      )}

      {mode === "demo" && (
        <section className="card card-tight stack" aria-label="Demo status state preview">
          <div className="row-between">
            <span className="small" style={{ fontWeight: 600 }}>
              State Preview (Demo Replay — inspect every RunStatus &amp; outcome)
            </span>
          </div>
          <div className="filter-pills">
            {DEMO_OUTCOME_SCENARIOS.map((sc) => (
              <button
                key={sc.key}
                type="button"
                className={`filter-pill ${previewScenario === sc.key ? "active" : ""}`}
                onClick={() => setPreviewScenario(sc.key)}
              >
                {sc.label}
              </button>
            ))}
          </div>
        </section>
      )}

      <section className="grid-4" aria-label="Run coverage summary">
        <div className="kpi">
          <span className="kpi-label">Capital Budget</span>
          <span className="kpi-value">{formatInr(report?.allocation?.capital_inr ?? run.request.capital_inr)}</span>
        </div>
        <div className="kpi">
          <span className="kpi-label">Screened Universe</span>
          <span className="kpi-value">
            {counts.all} {counts.all === 1 ? "instrument" : "instruments"}
          </span>
        </div>
        <div className="kpi">
          <span className="kpi-label">Eligible / Data-Limited</span>
          <span className="kpi-value">
            {counts.eligible} / {counts.data_limited}
          </span>
        </div>
        <div className="kpi">
          <span className="kpi-label">Residual Cash</span>
          <span className="kpi-value">{formatInr(report?.allocation?.cash_left_inr)}</span>
        </div>
      </section>

      {report && (
        <nav aria-label="Report sections" className="row" style={{ gap: 8, flexWrap: "wrap" }}>
          <a href="#allocation-heading" className="filter-pill" style={{ textDecoration: "none" }}>
            Allocation
          </a>
          <a href="#evidence" className="filter-pill" style={{ textDecoration: "none" }}>
            Evidence &amp; Source Age
          </a>
          <a href="#candidates" className="filter-pill" style={{ textDecoration: "none" }}>
            Candidate Comparison ({counts.all})
          </a>
        </nav>
      )}

      {report && (
        <section className="grid-2" aria-label="Decision summary">
          <div className="card card-tight stack" style={{ gap: 4 }}>
            <span className="kpi-label">1. What did you ask &amp; what was covered?</span>
            <span className="small">
              Budget {formatInr(run.request.capital_inr)} · {horizonLabel} ·{" "}
              {run.request.asset_types.map((t) => ASSET_TYPE_LABELS[t]).join(", ")}.{" "}
              Screened {counts.all} {counts.all === 1 ? "instrument" : "instruments"} ({counts.eligible} eligible,{" "}
              {counts.excluded} excluded, {counts.data_limited} lacking evidence/freshness).
              {run.request.instructions ? ` Note: “${run.request.instructions}”` : ""}
            </span>
          </div>
          <div className="card card-tight stack" style={{ gap: 4 }}>
            <span className="kpi-label">2. Why did these candidates rank?</span>
            <span className="small">
              {(() => {
                const top = report.candidates.find((c) => c.rank === 1) ?? report.candidates.find((c) => c.eligible);
                if (!top) return "No eligible candidate met budget and freshness rules; holding cash is preserved.";
                return `Top candidate: ${top.instrument_id}${top.score != null ? ` (score ${top.score})` : ""}. Ranked using deterministic horizon-weighted liquidity, trend, and risk factors — historical scores do not guarantee future returns.`;
              })()}
            </span>
          </div>
          <div className="card card-tight stack" style={{ gap: 4 }}>
            <span className="kpi-label">3. How fresh is the evidence?</span>
            <span className="small">
              As of {formatTimestamp(report.as_of)} · {report.synthetic ? "Synthetic / Fixture mode" : "Live market data"}.
              Facts are labeled below as observed, calculated, or unverified interpretation.
            </span>
          </div>
          <div className="card card-tight stack" style={{ gap: 4 }}>
            <span className="kpi-label">4. What are the limitations?</span>
            <span className="small">
              {report.limitations?.[0] ?? "Updated quotes, missing history coverage, or fee/horizon changes could alter rankings."}
            </span>
          </div>
        </section>
      )}

      {/* 1. Result & Feasible Allocation FIRST */}
      <section className="card stack" aria-labelledby="allocation-heading">
        <div className="row-between">
          <div>
            <h2 id="allocation-heading">
              {report?.outcome === "RANKED" ? "Recommended Allocation" : "Feasible Allocation"}
            </h2>
            <p className="small muted">
              {report
                ? `Data as of ${formatTimestamp(report.as_of)} · Method: ${
                    report.allocation?.method === "synthetic_fixture_only"
                      ? "Synthetic fixture allocation"
                      : (report.allocation?.method ?? "deterministic")
                  }`
                : "Allocation will appear once the research run finishes."}
            </p>
          </div>
          <Badge label={report?.outcome ?? run.status} tone={report?.outcome === "RANKED" ? "positive" : "neutral"} />
        </div>
        {report?.allocation?.positions?.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Instrument</th>
                  <th className="num">Qty</th>
                  <th className="num">Price</th>
                  <th className="num">Cost</th>
                  <th className="num">Fee</th>
                </tr>
              </thead>
              <tbody>
                {report.allocation.positions.map((pos) => (
                  <tr key={pos.instrument_id}>
                    <td>
                      <Link href={`/assets/${encodeURIComponent(pos.instrument_id)}?runId=${encodeURIComponent(run.id)}`} style={{ fontWeight: 600 }}>
                        {pos.instrument_id}
                      </Link>
                    </td>
                    <td className="num">{pos.quantity}</td>
                    <td className="num">{formatInr(pos.price_inr)}</td>
                    <td className="num">{formatInr(pos.cost_inr)}</td>
                    <td className="num">{formatInr(pos.fees_inr)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="small muted">No positions allocated in this run.</p>
        )}
        <div className="row-between small">
          <span className="muted">Values served verbatim from backend report (no browser math).</span>
          <strong>Cash remaining: {formatInr(report?.allocation?.cash_left_inr)}</strong>
        </div>
      </section>

      {/* 2. Evidence & Provenance Inspector */}
      <section id="evidence" className="card stack" aria-label="Evidence inspector">
        <div className="row-between">
          <div>
            <h2>Evidence &amp; Source Age</h2>
            <p className="small muted">
              Snapshot timestamp: {formatTimestamp(report?.as_of ?? run.request.as_of)} · Select any citation chip to inspect its persisted record.
            </p>
          </div>
          {selectedEvidence && (
            <button type="button" className="btn btn-sm" onClick={() => setSelectedEvidence(null)}>
              <IconX size={13} />
              <span>Close</span>
            </button>
          )}
        </div>
        {evidenceLoading ? (
          <p className="muted small">Fetching evidence metadata…</p>
        ) : !selectedEvidence ? (
          <p className="muted small">
            No citation selected yet. Click any <span className="mono">ev:…</span> chip below to verify source, retrieval time, digest, and rights.
          </p>
        ) : (
          <div className="grid-2" style={{ fontSize: 12.5 }}>
            <div className="stack" style={{ gap: 4 }}>
              <div>
                <strong>Evidence ID:</strong> <span className="mono">{selectedEvidence.evidence_id}</span>
              </div>
              <div>
                <strong>Source / Artifact:</strong> {selectedEvidence.source_id} /{" "}
                <span className="mono">{selectedEvidence.artifact_id}</span>
              </div>
              <div>
                <strong>Locator:</strong> {selectedEvidence.locator}
              </div>
              <div>
                <strong>Digest (SHA-256):</strong>{" "}
                <span className="mono" style={{ wordBreak: "break-all" }}>
                  {selectedEvidence.digest}
                </span>
              </div>
            </div>
            <div className="stack" style={{ gap: 4 }}>
              <div>
                <strong>Available at:</strong> {formatTimestamp(selectedEvidence.available_at)}
              </div>
              <div>
                <strong>Retrieved at:</strong> {formatTimestamp(selectedEvidence.retrieved_at)}
              </div>
              <div className="row" style={{ gap: 6, marginTop: 4 }}>
                <Badge label={`local_storage: ${selectedEvidence.rights.local_storage}`} tone="neutral" />
                <Badge label={`hosted_model: ${selectedEvidence.rights.hosted_model}`} tone="neutral" />
                <Badge label={`export: ${selectedEvidence.rights.export}`} tone="neutral" />
              </div>
            </div>
          </div>
        )}
      </section>

      {/* 3. Key Risks & Model Interpretation */}
      {report?.limitations && report.limitations.length > 0 && (
        <section className="banner banner-warning" aria-label="Key risks and limitations">
          <strong>Key Risks &amp; Data Limitations</strong>
          <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
            {report.limitations.map((lim) => (
              <li key={lim}>{lim}</li>
            ))}
          </ul>
        </section>
      )}

      {report?.claims && report.claims.length > 0 && (
        <section className="card stack" aria-labelledby="claims-heading">
          <div className="row-between">
            <h2 id="claims-heading">Model Findings &amp; Attributed Claims</h2>
            <Badge label={`${report.claims.length} attributed`} tone="neutral" />
          </div>
          <div className="stack" style={{ gap: 6 }}>
            {report.claims.slice(0, 12).map((cl) => {
              const vStatus = cl.verification_status ?? (cl.kind === "interpretation" ? "unverified" : "verified");
              const vTone = vStatus === "verified" ? "positive" : vStatus === "rejected" ? "negative" : "warning";
              return (
                <div
                  key={cl.claim_id}
                  className="row-between small"
                  style={{ paddingBottom: 6, borderBottom: "1px solid var(--border)", gap: 10 }}
                >
                  <span>
                    <Badge label={cl.kind} tone="neutral" />{" "}
                    <Badge label={vStatus} tone={vTone} />{" "}
                    <span style={{ marginLeft: 6 }}>{cl.text}</span>
                    {cl.verification_notes && cl.verification_notes.length > 0 && (
                      <span className="muted" style={{ display: "block", marginTop: 2, fontSize: 11.5 }}>
                        {cl.verification_notes.join(" · ")}
                      </span>
                    )}
                  </span>
                  <div className="row" style={{ gap: 4 }}>
                    {(cl.evidence_ids ?? []).map((evId) => (
                      <button
                        key={evId}
                        type="button"
                        className="citation-chip mono"
                        onClick={() => openEvidence(evId)}
                      >
                        {evId}
                      </button>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
          {report.rejected_claims && report.rejected_claims.length > 0 && (
            <div className="banner banner-negative" style={{ marginTop: 8 }}>
              <strong>Rejected Claims Audit ({report.rejected_claims.length})</strong>
              <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
                {report.rejected_claims.map((rc, idx) => (
                  <li key={String(rc.claim_id ?? idx)}>
                    <span className="mono">{String(rc.claim_id ?? "claim")}</span> ({String(rc.reason_code ?? "REJECTED")}):{" "}
                    {String(rc.message ?? rc.text ?? "")}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      {/* 4. Alternatives & Candidate Screening */}
      <section className="card stack" aria-labelledby="candidates-heading">
        <div className="row-between">
          <div>
            <h2 id="candidates-heading">Alternatives &amp; Candidate Screening</h2>
            <p className="small muted">
              Eligible candidates, hard exclusions, and data gaps from the backend report.
            </p>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <div style={{ position: "relative" }}>
              <IconSearch
                size={14}
                style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)", color: "var(--text-muted)" }}
              />
              <input
                type="search"
                className="input"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Filter ticker or reason…"
                aria-label="Filter candidates"
                style={{ paddingLeft: 30, width: 200 }}
              />
            </div>
          </div>
        </div>

        <div className="filter-pills" role="tablist" aria-label="Filter candidates by disposition">
          {(
            [
              ["all", `All (${counts.all})`],
              ["eligible", `Eligible (${counts.eligible})`],
              ["excluded", `Excluded (${counts.excluded})`],
              ["data_limited", `Data limited (${counts.data_limited})`],
            ] as Array<[FilterStatus, string]>
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={filterStatus === key}
              className={`filter-pill ${filterStatus === key ? "active" : ""}`}
              onClick={() => setFilterStatus(key)}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="table-wrap">
          <table>
            <caption className="sr-only">Candidate disposition table</caption>
            <thead>
              <tr>
                <th>Rank</th>
                <th>Instrument</th>
                <th>Status</th>
                <th>Reason</th>
                <th className="num">Score</th>
                <th className="num">Quote (INR)</th>
                <th>Evidence</th>
                <th className="num">Action</th>
              </tr>
            </thead>
            <tbody>
              {filteredCandidates.length === 0 ? (
                <tr>
                  <td colSpan={8} className="muted" style={{ textAlign: "center", padding: 20 }}>
                    {counts.all === 0
                      ? "No candidates were returned for this run."
                      : "No candidates match the active filter."}
                  </td>
                </tr>
              ) : (
                filteredCandidates.map((c) => {
                  const meta = candidateStatusMeta(c.status);
                  return (
                    <tr key={c.instrument_id}>
                      <td className="tabular small" style={{ fontWeight: 600 }}>
                        {c.rank ? `#${c.rank}` : "—"}
                      </td>
                      <td>
                        <Link
                          href={`/assets/${encodeURIComponent(c.instrument_id)}?runId=${encodeURIComponent(run.id)}`}
                          style={{ fontWeight: 700 }}
                        >
                          {c.instrument_id}
                        </Link>
                      </td>
                      <td>
                        <Badge label={meta.label} tone={meta.tone} />
                      </td>
                      <td className="small muted">
                        <span className="mono">{c.reason_code}</span>
                      </td>
                      <td className="num tabular small">
                        {c.score != null ? Number(c.score).toFixed(2) : "—"}
                      </td>
                      <td className="num tabular">{formatInr(c.price_inr)}</td>
                      <td>
                        <div className="row" style={{ gap: 4 }}>
                          {(c.evidence_ids ?? []).map((evId) => (
                            <button
                              key={evId}
                              type="button"
                              className="citation-chip mono"
                              onClick={() => openEvidence(evId)}
                            >
                              <IconFileText size={11} />
                              <span>{evId}</span>
                            </button>
                          ))}
                        </div>
                      </td>
                      <td className="num">
                        <Link
                          href={`/assets/${encodeURIComponent(c.instrument_id)}?runId=${encodeURIComponent(run.id)}`}
                          className="btn btn-sm"
                        >
                          Inspect
                        </Link>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
        <p className="small muted" style={{ margin: 0 }}>
          Factor scores reflect deterministic horizon-weighted liquidity, trend, and volatility inputs from the snapshot above and do not guarantee future returns.
        </p>
      </section>

      {/* 5. Technical Pipeline & Event Diagnostics (collapsed by default) */}
      <details className="card stack">
        <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: 14 }}>
          Pipeline Stages, Worker Tasks &amp; Event Log ({events.length} events · Stage: {run.stage})
        </summary>
        <div className="stack-lg" style={{ marginTop: 14 }}>
          <div className="stage-track">
            {STAGE_ORDER.map((st, idx) => {
              const cls = idx < currentStageIndex || run.status === "COMPLETE" ? "done" : idx === currentStageIndex ? "current" : "";
              return (
                <span key={st} className={`stage-pill ${cls}`}>
                  {st}
                </span>
              );
            })}
          </div>

          <div className="stack" style={{ gap: 8 }}>
            <div className="row-between">
              <strong style={{ fontSize: 13.5 }}>{mode === "live" ? "Worker Tasks" : "Demo Tasks"}</strong>
              <Badge
                label={mode === "live" ? `${liveTasks.length} recorded` : "Sample Preview"}
                tone={mode === "live" ? "positive" : "warning"}
              />
            </div>
            {(mode === "live" ? liveTasks : []).map((t) => (
              <div
                key={t.id}
                style={{
                  padding: "8px 12px",
                  borderRadius: "var(--radius-sm)",
                  border: "1px solid var(--border)",
                  background: "var(--bg-subtle)",
                  display: "flex",
                  justifyContent: "space-between",
                }}
              >
                <span className="mono small">{t.task_type} (Attempt {t.attempt_count}/{t.attempt_limit})</span>
                <Badge label={t.status} tone={t.status === "SUCCEEDED" ? "positive" : "neutral"} />
              </div>
            ))}
            {mode === "demo" &&
              DEMO_SUBAGENT_SAMPLES.map((sa) => (
                <div key={sa.id} className="small muted">
                  {sa.role}: {sa.status} ({sa.scope})
                </div>
              ))}
          </div>

          <div className="stack" style={{ gap: 8 }}>
            <div className="row-between">
              <strong style={{ fontSize: 13.5 }}>Event Log · Stream: {streamState}</strong>
              <div className="row">
                {mode === "demo" && (
                  <>
                    <button type="button" className="btn btn-sm" onClick={replayDuplicate}>
                      Replay duplicate seq
                    </button>
                    <button type="button" className="btn btn-sm" onClick={injectGap}>
                      Inject gap
                    </button>
                  </>
                )}
                <button type="button" className="btn btn-sm" onClick={loadSnapshot}>
                  <IconRefresh size={13} />
                  <span>Reconcile snapshot</span>
                </button>
              </div>
            </div>
            {hasGap && (
              <div className="banner banner-warning" role="alert">
                <strong>Sequence gap detected</strong>
                <span>One or more event sequence numbers are missing. Click &ldquo;Reconcile snapshot&rdquo; to recover.</span>
              </div>
            )}
            <ul className="event-list">
              {events.map((ev) => (
                <li key={ev.seq} className="event-item">
                  <span className="event-seq">#{ev.seq}</span>
                  <div className="stack" style={{ gap: 2 }}>
                    <strong className="mono">{ev.event_type}</strong>
                    <span className="muted mono" style={{ fontSize: 11.5 }}>
                      {JSON.stringify(ev.payload)}
                    </span>
                  </div>
                  <span className="small muted">{formatTimestamp(ev.committed_at)}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </details>
    </div>
  );
}
