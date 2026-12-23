"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { parseApiError } from "@/api/client-wrapper/errors";
import type { Run, RunEvent } from "@/api/client-wrapper/types";
import { IntakeForm } from "@/components/intake/IntakeForm";
import { Badge } from "@/components/ui/Badge";
import {
  IconArrowUp,
  IconChevronDown,
  IconClock,
  IconCopy,
  IconCpu,
  IconFileText,
  IconPanelLeft,
  IconPlus,
  IconSearch,
  IconStop,
  IconX,
} from "@/components/ui/Icons";
import { type DemoChatMessage, demoAdapter } from "@/lib/demo-adapter";
import { DEMO_SUBAGENT_SAMPLES } from "@/lib/demo-fixtures";
import { formatTimestamp, runStatusMeta } from "@/lib/format";
import { useWorkspace } from "@/lib/workspace-context";

interface ApiMessageRow {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  text: string;
  status: string;
  created_at?: string | null;
  run_id?: string | null;
  evidence_ids?: string[];
  synthetic?: boolean;
}

interface WorkerTaskRow {
  id: string;
  task_type: string;
  status: string;
  attempt_count: number;
  attempt_limit: number;
}

interface TraceStep {
  id: string;
  label: string;
  detail: string;
  state: "done" | "active" | "pending";
}

interface QueuedPrompt {
  id: string;
  text: string;
  createdAt: string;
}

function buildTraceForMessage(
  msg: DemoChatMessage,
  mode: string,
  events: RunEvent[],
): { summary: string; steps: TraceStep[]; searches: string[]; isSynthetic: boolean } {
  if (mode === "live") {
    const steps: TraceStep[] = events.slice(0, 6).map((ev) => ({
      id: `ev-${ev.seq}`,
      label: ev.event_type,
      detail: `Committed seq #${ev.seq} · ${formatTimestamp(ev.committed_at)}`,
      state: "done",
    }));
    const searches = (msg.evidenceIds ?? []).map((id) => `evidence:${id}`);
    return {
      summary:
        steps.length > 0
          ? `Engine trace · ${steps.length} committed events${searches.length ? ` · ${searches.length} evidence ${searches.length === 1 ? "ref" : "refs"}` : ""}`
          : "No committed run events yet",
      steps,
      searches,
      isSynthetic: Boolean(msg.synthetic),
    };
  }

  // Honest synthetic demo replay trace (never claims live LLM thoughts or live web search)
  const lower = msg.content.toLowerCase();
  const searches =
    msg.evidenceIds && msg.evidenceIds.length > 0
      ? msg.evidenceIds.map((id) => `fixture:${id}`)
      : ["fixture:EQ-A", "fixture:EQ-D", "fixture:EQ-E"];
  const steps: TraceStep[] = [
    {
      id: `${msg.id}-s1`,
      label: "Parsed session context",
      detail: "Anchored to pinned G0 synthetic request parameters (INR 5,000 · 30 calendar days).",
      state: "done",
    },
    {
      id: `${msg.id}-s2`,
      label: "Inspected fixture universe & exclusions",
      detail: lower.includes("eq-b") || lower.includes("excluded")
        ? "Verified EQ-B (exceeds budget), EQ-C (inactive), and EQ-E (stale quote) dispositions."
        : "Checked canonical tradability, whole-share affordability, and freshness status records.",
      state: "done",
    },
    {
      id: `${msg.id}-s3`,
      label: "Verified citation digests",
      detail: "Confirmed referenced evidence IDs match local synthetic bundle; zero live calls made.",
      state: "done",
    },
  ];
  return {
    summary: `Synthetic trace · ${steps.length} steps · ${searches.length} fixture ${searches.length === 1 ? "lookup" : "lookups"}`,
    steps,
    searches,
    isSynthetic: true,
  };
}

export default function SessionPage() {
  const params = useParams<{ sessionId: string }>();
  const sessionId = decodeURIComponent(params.sessionId);
  const { mode, sessions } = useWorkspace();

  const [messages, setMessages] = useState<DemoChatMessage[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [runEvents, setRunEvents] = useState<RunEvent[]>([]);
  const [workerTasks, setWorkerTasks] = useState<WorkerTaskRow[]>([]);
  const [sessionTitle, setSessionTitle] = useState("Research Session");

  const [drawerOpen, setDrawerOpen] = useState(true);
  const [selectedAgentId, setSelectedAgentId] = useState<string | null>(null);
  const [openTraces, setOpenTraces] = useState<Record<string, boolean>>({});

  const [composerText, setComposerText] = useState("");
  const [showRevision, setShowRevision] = useState(false);
  const [statusNote, setStatusNote] = useState<string | null>(null);

  // Live/active replay state — composer stays UNLOCKED so user can queue follow-up questions while running
  const [activeReplayStep, setActiveReplayStep] = useState<number>(-1);
  const [queuedPrompts, setQueuedPrompts] = useState<QueuedPrompt[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const timersRef = useRef<number[]>([]);
  const queueRef = useRef<QueuedPrompt[]>([]);
  const runningRef = useRef(false);
  const endRef = useRef<HTMLDivElement>(null);

  const activeRun = runs[0] ?? null;
  const isLiveRunActive =
    mode === "live" && activeRun !== null && (activeRun.status === "QUEUED" || activeRun.status === "RUNNING");
  const isEngineBusy = isLiveRunActive || activeReplayStep >= 0;

  useEffect(() => {
    queueRef.current = queuedPrompts;
  }, [queuedPrompts]);

  const loadSession = useCallback(async () => {
    if (mode === "demo") {
      const s = demoAdapter.getSession(sessionId);
      if (s) setSessionTitle(s.title);
      const loadedMsgs = demoAdapter.getMessages(sessionId);
      const loadedRuns = demoAdapter.listSessionRuns(sessionId);
      setMessages(loadedMsgs);
      setRuns(loadedRuns);
      if (loadedRuns[0]) setRunEvents(demoAdapter.getEvents(loadedRuns[0].id));
      return;
    }

    const match = sessions.find((s) => s.id === sessionId);
    if (match) setSessionTitle(match.title);

    try {
      const [mRes, rRes] = await Promise.all([
        fetch(`/api/v1/sessions/${encodeURIComponent(sessionId)}/messages`, { cache: "no-store" }),
        fetch(`/api/v1/sessions/${encodeURIComponent(sessionId)}/runs`, { cache: "no-store" }),
      ]);
      if (mRes.ok) {
        const data = (await mRes.json()) as { items?: ApiMessageRow[] };
        setMessages(
          (data.items ?? []).map((m) => ({
            id: m.id,
            sessionId: m.session_id,
            role: m.role,
            content: m.text,
            createdAt: m.created_at ?? new Date().toISOString(),
            runId: m.run_id ?? undefined,
            evidenceIds: m.evidence_ids ?? [],
            synthetic: m.synthetic ?? true,
          })),
        );
      }
      if (rRes.ok) {
        const rData = (await rRes.json()) as { items?: Run[] };
        const nextRuns = rData.items ?? [];
        setRuns(nextRuns);
        if (nextRuns[0]) {
          const rid = encodeURIComponent(nextRuns[0].id);
          const [tRes, eRes] = await Promise.all([
            fetch(`/api/v1/runs/${rid}/tasks`, { cache: "no-store" }),
            fetch(`/api/v1/runs/${rid}/events?after=0`, { cache: "no-store" }),
          ]);
          if (tRes.ok) {
            const tJson = (await tRes.json()) as { items?: WorkerTaskRow[] };
            setWorkerTasks(tJson.items ?? []);
          }
          if (eRes.ok) {
            const eJson = (await eRes.json()) as { items?: RunEvent[] };
            setRunEvents(eJson.items ?? []);
          }
        }
      }
    } catch {
      // Keep current state on transient poll error
    }
  }, [mode, sessionId, sessions]);

  useEffect(() => {
    if (window.innerWidth <= 1024) setDrawerOpen(false);
  }, []);

  useEffect(() => {
    loadSession();
  }, [loadSession]);

  // Poll in integrated mode so worker replies, tasks, and events stream into the UI automatically
  useEffect(() => {
    if (mode !== "live") return;
    const timer = window.setInterval(() => {
      loadSession();
    }, 1500);
    return () => window.clearInterval(timer);
  }, [mode, loadSession]);

  useEffect(() => {
    return () => {
      for (const id of timersRef.current) window.clearTimeout(id);
    };
  }, []);

  const clearReplayTimers = useCallback(() => {
    for (const id of timersRef.current) window.clearTimeout(id);
    timersRef.current = [];
  }, []);

  const runDemoTurn = useCallback(
    (promptText: string) => {
      runningRef.current = true;
      setActiveReplayStep(0);
      window.setTimeout(() => endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }), 60);

      const t1 = window.setTimeout(() => setActiveReplayStep(1), 550);
      const t2 = window.setTimeout(() => setActiveReplayStep(2), 1150);
      const t3 = window.setTimeout(() => {
        demoAdapter.postMessage(sessionId, promptText);
        loadSession();
        setActiveReplayStep(-1);
        runningRef.current = false;

        // If user asked/queued another question while running, process the next one immediately
        const nextQueue = queueRef.current;
        if (nextQueue.length > 0) {
          const [next, ...rest] = nextQueue;
          setQueuedPrompts(rest);
          queueRef.current = rest;
          runDemoTurn(next.text);
        } else {
          setStatusNote(null);
        }
      }, 1850);

      timersRef.current = [t1, t2, t3];
    },
    [loadSession, sessionId],
  );

  const handleStop = async () => {
    if (mode === "demo") {
      clearReplayTimers();
      setActiveReplayStep(-1);
      runningRef.current = false;
      setQueuedPrompts([]);
      setStatusNote("Synthetic replay stopped.");
      return;
    }

    if (!activeRun) return;
    try {
      const client = createApiClient();
      const res = await client.POST("/api/v1/runs/{run_id}/cancel", {
        params: { path: { run_id: activeRun.id } },
        body: { expected_version: activeRun.version },
      });
      if (res.data) {
        setStatusNote("Cancel command sent to PostgreSQL worker.");
        loadSession();
      } else {
        const parsed = parseApiError(res.error, res.response.status);
        setStatusNote(`${parsed.code}: ${parsed.message}`);
      }
    } catch (err) {
      const parsed = parseApiError(err, 0);
      setStatusNote(`${parsed.code}: ${parsed.message}`);
    }
  };

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const content = composerText.trim();
    if (!content) return;
    setComposerText("");
    setStatusNote(null);

    if (mode === "demo") {
      // Allow asking/queueing questions right while the active synthetic turn is running
      if (runningRef.current) {
        const item: QueuedPrompt = {
          id: `q-${Date.now()}`,
          text: content,
          createdAt: new Date().toISOString(),
        };
        setQueuedPrompts((prev) => [...prev, item]);
        setStatusNote("Question queued — it will run right after the current response finishes.");
        return;
      }
      runDemoTurn(content);
      return;
    }

    setSubmitting(true);
    try {
      const client = createApiClient();
      const res = await client.POST("/api/v1/sessions/{session_id}/messages", {
        params: { path: { session_id: sessionId } },
        body: { text: content, parent_run_id: activeRun?.id ?? null },
      });
      if (!res.data) {
        const parsed = parseApiError(res.error, res.response.status);
        setStatusNote(`${parsed.code}: ${parsed.message}`);
        setComposerText(content);
        return;
      }
      setStatusNote(
        isLiveRunActive
          ? "Question persisted and queued while the worker finishes the active run."
          : "Question persisted to PostgreSQL and queued for the durable worker.",
      );
      loadSession();
    } catch (err) {
      const parsed = parseApiError(err, 0);
      setStatusNote(`${parsed.code}: ${parsed.message}`);
      setComposerText(content);
    } finally {
      setSubmitting(false);
    }
  };

  const toggleTrace = (msgId: string) => {
    setOpenTraces((prev) => ({ ...prev, [msgId]: !prev[msgId] }));
  };

  const copyText = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setStatusNote("Copied response to clipboard.");
    } catch {
      setStatusNote("Clipboard unavailable in this browser context.");
    }
  };

  const replaySteps: TraceStep[] = useMemo(
    () => [
      {
        id: "live-0",
        label: "Reading prompt & pinned constraints",
        detail: "Checking session history, INR capital budget, and horizon rules.",
        state: activeReplayStep > 0 ? "done" : activeReplayStep === 0 ? "active" : "pending",
      },
      {
        id: "live-1",
        label: "Querying local G0 fixture records",
        detail: "Inspecting EQ-A, EQ-B, EQ-C, EQ-D, and EQ-E dispositions & evidence digests.",
        state: activeReplayStep > 1 ? "done" : activeReplayStep === 1 ? "active" : "pending",
      },
      {
        id: "live-2",
        label: "Composing grounded response",
        detail: "Synthetic replay only — no live web search or paid LLM call.",
        state: activeReplayStep === 2 ? "active" : "pending",
      },
    ],
    [activeReplayStep],
  );

  const subagentItems = useMemo(() => {
    if (mode === "live") {
      return workerTasks.map((t) => ({
        id: t.id,
        role: t.task_type,
        status: t.status,
        scope: `Attempt ${t.attempt_count}/${t.attempt_limit}`,
        detail: `PostgreSQL durable worker task · ID ${t.id.slice(0, 8)}`,
        synthetic: false,
      }));
    }
    return DEMO_SUBAGENT_SAMPLES.map((sa) => ({
      id: sa.id,
      role: sa.role,
      status: activeReplayStep >= 0 && sa.id === "sa-1" ? "running" : sa.status,
      scope: sa.scope,
      detail: `${sa.obligations} · Attempt ${sa.attempts}`,
      synthetic: true,
    }));
  }, [activeReplayStep, mode, workerTasks]);

  const activeAgentCount = subagentItems.filter((a) =>
    ["running", "RUNNING", "QUEUED", "queued"].includes(a.status),
  ).length;

  return (
    <div className={`chat-studio-shell ${drawerOpen ? "" : "drawer-closed"}`}>
      {/* Collapsible Left Subagents & Research Activity Drawer */}
      {drawerOpen && (
        <aside className="subagents-drawer" aria-label="Subagents and research tasks">
          <div className="subagents-drawer-header">
            <div className="row" style={{ gap: 8 }}>
              <IconCpu size={15} style={{ color: "var(--accent)" }} />
              <strong style={{ fontSize: 13 }}>Subagents</strong>
              <Badge label={`${subagentItems.length}`} tone="neutral" />
            </div>
            <button
              type="button"
              className="btn btn-sm btn-ghost"
              style={{ height: 28, padding: "0 7px" }}
              onClick={() => setDrawerOpen(false)}
              aria-label="Hide subagents panel"
            >
              <IconX size={14} />
            </button>
          </div>

          <div className="row-between small muted">
            <span>{mode === "live" ? "Durable worker tasks" : "Synthetic trace preview"}</span>
            {activeAgentCount > 0 && (
              <span className="row" style={{ gap: 5, color: "var(--accent)" }}>
                <span className="pulse-dot" aria-hidden="true" />
                <span>{activeAgentCount} active</span>
              </span>
            )}
          </div>

          <div className="stack" style={{ gap: 8 }}>
            {subagentItems.length === 0 ? (
              <p className="small muted" style={{ padding: "8px 4px" }}>
                No durable worker tasks recorded for this session yet.
              </p>
            ) : subagentItems.map((sa) => {
              const expanded = selectedAgentId === sa.id;
              const isDone = ["completed", "SUCCEEDED"].includes(sa.status);
              const isRun = ["running", "RUNNING", "QUEUED"].includes(sa.status);
              const tone = isDone ? "positive" : isRun ? "warning" : sa.status === "blocked" ? "negative" : "neutral";
              return (
                <div key={sa.id} className={`subagent-card ${expanded ? "active" : ""}`}>
                  <button
                    type="button"
                    className="subagent-card-btn"
                    aria-expanded={expanded}
                    onClick={() => setSelectedAgentId((prev) => (prev === sa.id ? null : sa.id))}
                  >
                    <div className="row-between" style={{ width: "100%", gap: 6 }}>
                      <strong style={{ fontSize: 12.5, lineHeight: 1.3 }}>{sa.role}</strong>
                      <Badge label={sa.status} tone={tone} />
                    </div>
                    <span className="small muted" style={{ fontSize: 11.5 }}>
                      {sa.scope}
                    </span>
                  </button>
                  {expanded && (
                    <div className="subagent-card-body">
                      <span>{sa.detail}</span>
                      {sa.synthetic && (
                        <span className="small muted">Explicitly synthetic preview (no live LLM call).</span>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {runs.length > 0 && (
            <div style={{ marginTop: "auto", paddingTop: 12, borderTop: "1px solid var(--border)" }} className="stack">
              <span className="small muted" style={{ fontWeight: 600 }}>
                Linked Reports
              </span>
              {runs.map((r) => {
                const meta = runStatusMeta(r.status);
                return (
                  <Link
                    key={r.id}
                    href={`/sessions/${encodeURIComponent(sessionId)}/runs/${encodeURIComponent(r.id)}`}
                    className="btn btn-sm"
                    style={{ justifyContent: "space-between", width: "100%" }}
                  >
                    <span className="row" style={{ gap: 6 }}>
                      <IconFileText size={13} />
                      <span>Run v{r.version}</span>
                    </span>
                    <Badge label={meta.label} tone={meta.tone} />
                  </Link>
                );
              })}
            </div>
          )}
        </aside>
      )}

      {/* Main Conversational Research Pane */}
      <div className="chat-main-pane">
        <div className="chat-pane-header">
          <div className="row" style={{ gap: 10, minWidth: 0 }}>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setDrawerOpen((v) => !v)}
              aria-expanded={drawerOpen}
              aria-label="Toggle subagents sidebar"
            >
              <IconPanelLeft size={14} />
              <span>Subagents</span>
            </button>
            <div style={{ minWidth: 0 }}>
              <h1 style={{ fontSize: 16, lineHeight: 1.2, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                {sessionTitle}
              </h1>
              <span className="small muted mono" style={{ fontSize: 11 }}>
                {mode === "demo" ? "Synthetic fixture session" : sessionId}
              </span>
            </div>
          </div>

          <div className="page-actions">
            {isEngineBusy && (
              <span className="badge badge-warning">
                <span className="pulse-dot" aria-hidden="true" />
                <span>{mode === "live" ? activeRun?.stage ?? "Running" : "Replay running"}</span>
              </span>
            )}
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setShowRevision((v) => !v)}
            >
              <IconPlus size={14} />
              <span>{showRevision ? "Hide revision" : "New revision"}</span>
            </button>
          </div>
        </div>

        <div className="chat-scroll-column">
          {showRevision && (
            <section className="card" aria-label="Start a new revision run">
              <div className="card-header">
                <div>
                  <h2>New research revision</h2>
                  <p className="small muted">Preserves prior reports while starting a revised snapshot.</p>
                </div>
              </div>
              <IntakeForm compact existingSessionId={sessionId} parentRunId={activeRun?.id} />
            </section>
          )}

          {messages.length === 0 ? (
            <div className="banner banner-info">
              <strong>No messages yet in this session</strong>
              <span>Ask a research question below to inspect reasoning steps, evidence lookups, and candidate decisions.</span>
            </div>
          ) : (
            messages.map((m) => {
              if (m.role === "user") {
                return (
                  <div key={m.id} className="chat-msg-row">
                    <div className="chat-msg-user">
                      <p>{m.content}</p>
                      <div className="small muted" style={{ marginTop: 4, textAlign: "right", fontSize: 11 }}>
                        {formatTimestamp(m.createdAt)}
                      </div>
                    </div>
                  </div>
                );
              }

              const trace = buildTraceForMessage(m, mode, runEvents);
              const isOpen = Boolean(openTraces[m.id]);

              return (
                <article key={m.id} className="chat-msg-assistant">
                  <div className="chat-avatar" aria-hidden="true">
                    RL
                  </div>
                  <div className="chat-assistant-content">
                    <div className="row" style={{ gap: 8 }}>
                      <strong style={{ fontSize: 13 }}>RupeeLens</strong>
                      {m.synthetic && <Badge label="Synthetic" tone="warning" />}
                      <span className="small muted" style={{ fontSize: 11.5 }}>
                        {formatTimestamp(m.createdAt)}
                      </span>
                    </div>

                    {/* Inline collapsible Reasoning & Search Trace */}
                    <div className="reasoning-box">
                      <button
                        type="button"
                        className="reasoning-toggle"
                        aria-expanded={isOpen}
                        onClick={() => toggleTrace(m.id)}
                      >
                        <span className="row" style={{ gap: 7 }}>
                          <IconSearch size={13} style={{ color: "var(--accent)" }} />
                          <span>{trace.summary}</span>
                        </span>
                        <IconChevronDown
                          size={14}
                          style={{
                            transform: isOpen ? "rotate(180deg)" : "none",
                            transition: "transform 160ms var(--ease-out)",
                          }}
                        />
                      </button>

                      {isOpen && (
                        <div className="reasoning-body">
                          <ul className="reasoning-step-list">
                            {trace.steps.map((st) => (
                              <li key={st.id} className="reasoning-step">
                                <span className={`reasoning-step-dot ${st.state}`} aria-hidden="true" />
                                <div>
                                  <strong style={{ color: "var(--text-primary)", fontSize: 12.5 }}>{st.label}</strong>
                                  <div className="muted" style={{ fontSize: 12 }}>
                                    {st.detail}
                                  </div>
                                </div>
                              </li>
                            ))}
                          </ul>
                          <section className="search-query-row" aria-label="Evidence and fixture lookups">
                            {trace.searches.map((q) => (
                              <span key={q} className="search-chip">
                                <IconSearch size={11} />
                                <span>{q}</span>
                              </span>
                            ))}
                          </section>
                        </div>
                      )}
                    </div>

                    <p>{m.content}</p>

                    <div className="chat-action-bar">
                      {m.runId && (
                        <Link
                          href={`/sessions/${encodeURIComponent(sessionId)}/runs/${encodeURIComponent(m.runId)}`}
                          className="citation-chip"
                        >
                          <IconFileText size={12} />
                          <span>Open Run Report</span>
                        </Link>
                      )}
                      {(m.evidenceIds ?? []).map((evId) => (
                        <Link
                          key={evId}
                          href={
                            m.runId
                              ? `/sessions/${encodeURIComponent(sessionId)}/runs/${encodeURIComponent(m.runId)}#evidence`
                              : "/assets/EQ-A"
                          }
                          className="citation-chip mono"
                        >
                          {evId}
                        </Link>
                      ))}
                      <button
                        type="button"
                        className="citation-chip"
                        onClick={() => copyText(m.content)}
                        aria-label="Copy assistant response"
                      >
                        <IconCopy size={12} />
                        <span>Copy</span>
                      </button>
                    </div>
                  </div>
                </article>
              );
            })
          )}

          {/* Active Running Reasoning Stream */}
          {isEngineBusy && (
            <article className="chat-msg-assistant" aria-live="polite">
              <div className="chat-avatar" aria-hidden="true">
                RL
              </div>
              <div className="chat-assistant-content">
                <div className="row" style={{ gap: 8 }}>
                  <strong style={{ fontSize: 13 }}>RupeeLens</strong>
                  <Badge
                    label={mode === "live" ? `Worker · ${activeRun?.stage ?? "RUNNING"}` : "Synthetic replay running"}
                    tone="warning"
                  />
                </div>
                <div className="reasoning-box" style={{ borderColor: "var(--accent-border)" }}>
                  <div className="reasoning-toggle" style={{ cursor: "default" }}>
                    <span className="row" style={{ gap: 8 }}>
                      <span className="pulse-dot" aria-hidden="true" />
                      <span>
                        {mode === "live"
                          ? "Executing durable worker stages — you can ask another question below right now."
                          : "Stepping through synthetic fixture reasoning — type below to queue a follow-up."}
                      </span>
                    </span>
                  </div>
                  <div className="reasoning-body">
                    <ul className="reasoning-step-list">
                      {(mode === "live"
                        ? runEvents.slice(-3).map((ev) => ({
                            id: `lev-${ev.seq}`,
                            label: ev.event_type,
                            detail: `seq #${ev.seq} · committed`,
                            state: "done" as const,
                          }))
                        : replaySteps
                      ).map((st) => (
                        <li key={st.id} className="reasoning-step">
                          <span className={`reasoning-step-dot ${st.state}`} aria-hidden="true" />
                          <div>
                            <strong style={{ color: "var(--text-primary)", fontSize: 12.5 }}>{st.label}</strong>
                            <div className="muted" style={{ fontSize: 12 }}>
                              {st.detail}
                            </div>
                          </div>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            </article>
          )}

          {/* Queued Questions Asked While Running */}
          {queuedPrompts.map((qp) => (
            <div key={qp.id} className="chat-msg-row">
              <div className="chat-msg-user" style={{ borderColor: "var(--accent-border)" }}>
                <div className="row" style={{ gap: 6, marginBottom: 4 }}>
                  <IconClock size={12} style={{ color: "var(--accent)" }} />
                  <span className="small" style={{ color: "var(--accent)", fontWeight: 600 }}>
                    Queued while running
                  </span>
                </div>
                <p>{qp.text}</p>
              </div>
            </div>
          ))}

          <div ref={endRef} />
        </div>

        {/* Sticky Floating Composer Dock — never disabled during active runs */}
        <div className="chat-composer-dock">
          <div className="chat-composer-inner">
            {(statusNote || queuedPrompts.length > 0) && (
              <div className="queue-strip" role="status">
                <span>
                  {queuedPrompts.length > 0
                    ? `${queuedPrompts.length} follow-up ${queuedPrompts.length === 1 ? "question" : "questions"} queued while running`
                    : statusNote}
                </span>
                {queuedPrompts.length > 0 && (
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    style={{ height: 24, padding: "0 8px", fontSize: 11.5, color: "var(--accent)" }}
                    onClick={() => setQueuedPrompts([])}
                  >
                    Clear queue
                  </button>
                )}
              </div>
            )}

            <form onSubmit={handleSend} className="chat-composer-box">
              <label htmlFor="followup-input" className="sr-only">
                Ask a research question or queue a follow-up while running
              </label>
              <textarea
                id="followup-input"
                className="chat-composer-textarea"
                value={composerText}
                onChange={(e) => setComposerText(e.target.value)}
                placeholder={
                  isEngineBusy
                    ? "Ask another question while it runs — it will be queued automatically…"
                    : "Ask a follow-up about candidates, exclusions, stale data, risks, or allocation…"
                }
                rows={2}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    if (composerText.trim() && !submitting) {
                      e.currentTarget.form?.requestSubmit();
                    }
                  }
                }}
              />
              <div className="row-between">
                <span className="small muted" style={{ fontSize: 11.5 }}>
                  {mode === "demo"
                    ? "Synthetic replay · Enter to send · Ask anytime even while running"
                    : "PostgreSQL persisted · Worker responds asynchronously · Enter to send"}
                </span>
                <div className="row" style={{ gap: 8 }}>
                  {isEngineBusy && (
                    <button type="button" className="chat-stop-btn" onClick={handleStop}>
                      <IconStop size={12} />
                      <span>Stop</span>
                    </button>
                  )}
                  <button
                    type="submit"
                    className="composer-send-btn"
                    disabled={submitting || !composerText.trim()}
                    aria-label={isEngineBusy ? "Queue follow-up question" : "Send follow-up message"}
                    title={isEngineBusy ? "Queue question while running" : "Send message"}
                  >
                    <IconArrowUp size={16} />
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
