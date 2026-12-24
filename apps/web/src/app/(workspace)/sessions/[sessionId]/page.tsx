"use client";

import { AnimatePresence } from "motion/react";
import * as m from "motion/react-m";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { parseApiError } from "@/api/client-wrapper/errors";
import type { Run, RunEvent } from "@/api/client-wrapper/types";
import { IntakeForm } from "@/components/intake/IntakeForm";
import { AiLeftSidebar, type BackgroundTaskSummary } from "@/components/research/AiLeftSidebar";
import { Badge } from "@/components/ui/Badge";
import {
  IconArrowUp,
  IconBrain,
  IconChevronDown,
  IconClock,
  IconCopy,
  IconCpu,
  IconFileText,
  IconPanelLeft,
  IconPaperclip,
  IconPlus,
  IconSearch,
  IconStop,
  IconX,
} from "@/components/ui/Icons";
import { type DemoChatMessage, demoAdapter } from "@/lib/demo-adapter";
import { DEMO_SUBAGENT_SAMPLES } from "@/lib/demo-fixtures";
import { formatTimestamp, runStatusMeta } from "@/lib/format";
import {
  type AttachedLocalDoc,
  buildPromptWithDocs,
  parseLocalDocument,
} from "@/lib/local-doc-parser";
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

function renderInline(text: string): React.ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    const k = `in-${idx}-${part.slice(0, 10)}`;
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={k}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code key={k} className="mono" style={{ fontSize: "0.9em", padding: "1px 5px", borderRadius: 4, background: "var(--bg-muted)" }}>
          {part.slice(1, -1)}
        </code>
      );
    }
    return part;
  });
}

function FormattedReply({ text }: { text: string }) {
  const lines = text.split(/\r?\n/);
  return (
    <div className="stack" style={{ gap: 6, lineHeight: 1.6 }}>
      {lines.map((raw, idx) => {
        const line = raw.trim();
        const k = `ln-${idx}-${line.slice(0, 12)}`;
        if (!line) return <div key={k} style={{ height: 4 }} />;
        if (line.startsWith("### ") || line.startsWith("## ") || line.startsWith("# ")) {
          const clean = line.replace(/^#{1,3}\s+/, "");
          return (
            <h4 key={k} style={{ fontSize: 14.5, fontWeight: 700, marginTop: 6, marginBottom: 2, color: "var(--text-primary)" }}>
              {renderInline(clean)}
            </h4>
          );
        }
        if (line.startsWith("- ") || line.startsWith("* ")) {
          return (
            <div key={k} style={{ display: "flex", gap: 8, paddingLeft: 4 }}>
              <span style={{ color: "var(--accent)", fontWeight: 700 }}>•</span>
              <span>{renderInline(line.slice(2))}</span>
            </div>
          );
        }
        return (
          <p key={k} style={{ margin: 0 }}>
            {renderInline(line)}
          </p>
        );
      })}
    </div>
  );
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
  const [sessionCreatedAt, setSessionCreatedAt] = useState<string | null>(null);
  const [sessionLoading, setSessionLoading] = useState(true);
  const [sessionLoadError, setSessionLoadError] = useState<string | null>(null);

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(true);
  const [showBrain, setShowBrain] = useState(true);
  const [selectedAgentId, setSelectedAgentId] = useState<string | null>(null);
  const [openTraces, setOpenTraces] = useState<Record<string, boolean>>({});

  const [composerText, setComposerText] = useState("");
  const [attachedDocs, setAttachedDocs] = useState<AttachedLocalDoc[]>([]);
  const [docLoading, setDocLoading] = useState(false);
  const [showRevision, setShowRevision] = useState(false);
  const [statusNote, setStatusNote] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const savedBrain = window.localStorage.getItem("ira-show-brain");
    if (savedBrain === "0") setShowBrain(false);
  }, []);

  const handleToggleBrain = (next: boolean) => {
    setShowBrain(next);
    try {
      window.localStorage.setItem("ira-show-brain", next ? "1" : "0");
    } catch {
      // ignore
    }
  };

  const handleFilePick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    setDocLoading(true);
    try {
      const parsed: AttachedLocalDoc[] = [];
      for (const file of Array.from(files)) {
        parsed.push(await parseLocalDocument(file));
      }
      setAttachedDocs((prev) => [...prev, ...parsed]);
    } catch {
      setStatusNote("Could not read one of the selected files.");
    } finally {
      setDocLoading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  // Live/active replay state — composer stays UNLOCKED so user can queue follow-up questions while running
  const [activeReplayStep, setActiveReplayStep] = useState<number>(-1);
  const [queuedPrompts, setQueuedPrompts] = useState<QueuedPrompt[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [chatPending, setChatPending] = useState(false);
  const [inspectedEvidence, setInspectedEvidence] = useState<{
    id: string;
    loading: boolean;
    error: string | null;
    data: {
      evidence_id: string;
      source_id: string;
      artifact_id: string;
      digest: string;
      locator: string;
      retrieved_at: string;
      rights?: { local_model?: boolean; hosted_model?: boolean; export?: boolean };
    } | null;
  } | null>(null);
  const autochatRanRef = useRef(false);
  const evidenceTriggerRef = useRef<HTMLElement | null>(null);
  const timersRef = useRef<number[]>([]);
  const queueRef = useRef<QueuedPrompt[]>([]);
  const runningRef = useRef(false);
  const endRef = useRef<HTMLDivElement>(null);

  const activeRun = runs[0] ?? null;
  const isLiveRunActive =
    mode === "live" && activeRun !== null && (activeRun.status === "QUEUED" || activeRun.status === "RUNNING");
  const hasSubagents = mode === "live" ? workerTasks.length > 0 : runs.length > 0;
  const isEngineBusy = isLiveRunActive || activeReplayStep >= 0 || chatPending;

  useEffect(() => {
    queueRef.current = queuedPrompts;
  }, [queuedPrompts]);

  const loadSession = useCallback(async () => {
    if (mode === "checking") {
      setSessionLoading(true);
      return;
    }
    setSessionLoadError(null);
    if (mode === "demo") {
      const s = demoAdapter.getSession(sessionId);
      if (s) {
        setSessionTitle(s.title);
        setSessionCreatedAt(s.created_at);
      }
      const loadedMsgs = demoAdapter.getMessages(sessionId);
      const loadedRuns = demoAdapter.listSessionRuns(sessionId);
      setMessages(loadedMsgs);
      setRuns(loadedRuns);
      if (loadedRuns[0]) setRunEvents(demoAdapter.getEvents(loadedRuns[0].id));
      setSessionLoading(false);
      return;
    }

    const match = sessions.find((s) => s.id === sessionId);
    if (match) {
      setSessionTitle(match.title);
      setSessionCreatedAt(match.created_at);
    }

    try {
      const [mRes, rRes] = await Promise.all([
        fetch(`/api/v1/sessions/${encodeURIComponent(sessionId)}/messages`, { cache: "no-store" }),
        fetch(`/api/v1/sessions/${encodeURIComponent(sessionId)}/runs`, { cache: "no-store" }),
      ]);
      if (!mRes.ok && !rRes.ok) {
        setSessionLoadError(`Unable to load session (HTTP ${mRes.status || rRes.status}).`);
      }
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
      setSessionLoadError("Network error while loading saved session state.");
    } finally {
      setSessionLoading(false);
    }
  }, [mode, sessionId, sessions]);

  useEffect(() => {
    loadSession();
  }, [loadSession]);

  // Poll in integrated mode ONLY when a multi-stage worker run is active
  useEffect(() => {
    if (mode !== "live" || !isLiveRunActive) return;
    const timer = window.setInterval(() => {
      loadSession();
    }, 1500);
    return () => window.clearInterval(timer);
  }, [isLiveRunActive, mode, loadSession]);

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

  const sendDirectChat = useCallback(
    async (promptText: string) => {
      const optimisticId = `local-user-${Date.now()}`;
      setMessages((prev) => [
        ...prev,
        {
          id: optimisticId,
          sessionId,
          role: "user",
          content: promptText,
          createdAt: new Date().toISOString(),
          synthetic: false,
        },
      ]);
      setChatPending(true);
      setSubmitting(true);
      window.setTimeout(() => endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }), 60);

      try {
        const res = await fetch(`/api/v1/sessions/${encodeURIComponent(sessionId)}/chat`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: promptText, parent_run_id: activeRun?.id ?? null }),
        });
        if (!res.ok) {
          let detail = `HTTP ${res.status}`;
          try {
            const errJson = (await res.json()) as { message?: string; detail?: string };
            detail = errJson.message || errJson.detail || detail;
          } catch {
            // ignore
          }
          setStatusNote(`AI research request failed: ${detail}`);
          return;
        }
        const data = (await res.json()) as {
          provider?: string;
          model?: string;
          lookups?: Array<{ symbol?: string; price_inr?: string | number }>;
        };
        if (data.lookups && data.lookups.length > 0) {
          const summary = data.lookups
            .slice(0, 3)
            .map((l) => `${l.symbol ?? "Stock"} ₹${l.price_inr ?? "—"}`)
            .join(" · ");
          setStatusNote(`Grounded with live Upstox quotes (${summary}) via ${data.model ?? data.provider ?? "AI"}.`);
        } else {
          setStatusNote(`Answered via ${data.model ?? data.provider ?? "AI"}.`);
        }
        await loadSession();
      } catch (err) {
        const parsed = parseApiError(err, 0);
        setStatusNote(`${parsed.code}: ${parsed.message}`);
      } finally {
        setChatPending(false);
        setSubmitting(false);
        window.setTimeout(() => endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }), 80);
      }
    },
    [activeRun?.id, loadSession, sessionId],
  );

  const closeEvidenceModal = useCallback(() => {
    setInspectedEvidence(null);
    window.setTimeout(() => evidenceTriggerRef.current?.focus(), 0);
  }, []);

  const inspectEvidence = async (evId: string, trigger?: HTMLElement | null) => {
    if (trigger) evidenceTriggerRef.current = trigger;
    setInspectedEvidence({ id: evId, loading: true, error: null, data: null });
    try {
      const res = await fetch(`/api/v1/evidence/${encodeURIComponent(evId)}`, { cache: "no-store" });
      if (!res.ok) {
        setInspectedEvidence({
          id: evId,
          loading: false,
          error: `Evidence record not found (HTTP ${res.status}).`,
          data: null,
        });
        return;
      }
      const data = await res.json();
      setInspectedEvidence({ id: evId, loading: false, error: null, data });
    } catch (err) {
      setInspectedEvidence({
        id: evId,
        loading: false,
        error: err instanceof Error ? err.message : "Failed to load evidence record.",
        data: null,
      });
    }
  };

  useEffect(() => {
    if (!inspectedEvidence) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeEvidenceModal();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [closeEvidenceModal, inspectedEvidence]);

  useEffect(() => {
    if (mode !== "live" || autochatRanRef.current || typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const autochat = params.get("autochat");
    if (autochat?.trim()) {
      autochatRanRef.current = true;
      window.history.replaceState({}, "", window.location.pathname);
      void sendDirectChat(autochat.trim());
    }
  }, [mode, sendDirectChat]);

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const raw = composerText.trim();
    if (!raw && attachedDocs.length === 0) return;
    const content = buildPromptWithDocs(
      raw || `Analyze attached document(s): ${attachedDocs.map((d) => d.name).join(", ")}`,
      attachedDocs,
    );
    setComposerText("");
    setAttachedDocs([]);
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

    await sendDirectChat(content);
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

  const backgroundTasks: BackgroundTaskSummary[] = useMemo(() => {
    const list: BackgroundTaskSummary[] = runs.map((r) => ({
      id: r.id,
      label: `Run v${r.version}`,
      status:
        r.status === "RUNNING"
          ? "running"
          : r.status === "QUEUED"
            ? "queued"
            : r.status === "COMPLETE" || r.status === "PARTIAL"
              ? "complete"
              : "failed",
      stage: r.stage,
      href: `/sessions/${encodeURIComponent(sessionId)}/runs/${encodeURIComponent(r.id)}`,
    }));
    for (const wt of workerTasks) {
      list.push({
        id: wt.id,
        label: wt.task_type,
        status:
          wt.status === "RUNNING"
            ? "running"
            : wt.status === "QUEUED"
              ? "queued"
              : wt.status === "SUCCEEDED"
                ? "complete"
                : "failed",
        stage: `Attempt ${wt.attempt_count}/${wt.attempt_limit}`,
      });
    }
    return list;
  }, [runs, sessionId, workerTasks]);

  return (
    <div className="ai-env-shell">
      <AiLeftSidebar
        open={historyOpen}
        onClose={() => setHistoryOpen(false)}
        showBrain={showBrain}
        onToggleBrain={handleToggleBrain}
        backgroundTasks={backgroundTasks}
      />

    <div className={`chat-studio-shell ${drawerOpen && hasSubagents ? "" : "drawer-closed"}`} style={{ flex: 1, minWidth: 0 }}>
      {/* Collapsible Left Subagents & Research Activity Drawer — only rendered when multi-stage worker tasks exist */}
      {drawerOpen && hasSubagents && (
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
              className="btn btn-sm btn-ghost"
              onClick={() => setHistoryOpen((v) => !v)}
              aria-label="Toggle previous chats sidebar"
              title="Toggle history & controls"
            >
              <IconPanelLeft size={15} />
            </button>
            {hasSubagents && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => setDrawerOpen((v) => !v)}
                aria-expanded={drawerOpen}
                aria-label="Toggle subagents sidebar"
              >
                <IconBrain size={14} />
                <span>Subagents ({subagentItems.length})</span>
              </button>
            )}
            <div style={{ minWidth: 0 }}>
              <h1 style={{ fontSize: 16, lineHeight: 1.2, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                {sessionTitle}
              </h1>
              <span className="small muted" style={{ fontSize: 11.5 }}>
                {mode === "demo"
                  ? "Synthetic fixture session"
                  : sessionCreatedAt
                    ? `Saved session · ${formatTimestamp(sessionCreatedAt)}`
                    : "Saved research session"}
                {activeRun ? ` · Run v${activeRun.version} (${runStatusMeta(activeRun.status).label})` : ""}
              </span>
            </div>
          </div>

          <div className="page-actions">
            {isEngineBusy && (
              <span className="badge badge-warning">
                <span className="pulse-dot" aria-hidden="true" />
                <span>{chatPending ? "Thinking (Live Upstox + AI)" : mode === "live" ? activeRun?.stage ?? "Running" : "Replay running"}</span>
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

          {sessionLoading ? (
            <div className="banner banner-info" role="status">
              <strong>Loading session &amp; research status…</strong>
              <span>Fetching saved messages, research runs, and committed events.</span>
            </div>
          ) : sessionLoadError ? (
            <div className="banner banner-negative" role="alert">
              <strong>Could not load saved session</strong>
              <span>{sessionLoadError}</span>
            </div>
          ) : activeRun ? (
            <section
              className="card stack"
              style={{ padding: "14px 16px", borderColor: activeRun.status === "FAILED" ? "var(--neg-border)" : activeRun.status === "COMPLETE" ? "var(--pos-border)" : "var(--border)" }}
              aria-label="Latest research run status"
            >
              <div className="row-between" style={{ flexWrap: "wrap", gap: 10 }}>
                <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                  <Badge label={runStatusMeta(activeRun.status).label} tone={runStatusMeta(activeRun.status).tone} />
                  <strong style={{ fontSize: 14 }}>
                    {activeRun.status === "COMPLETE"
                      ? `Research report v${activeRun.version} is ready`
                      : activeRun.status === "PARTIAL"
                        ? `Partial report v${activeRun.version} available (data limitations)`
                        : activeRun.status === "FAILED"
                          ? `Research run v${activeRun.version} failed`
                          : activeRun.status === "CANCELLED"
                            ? `Research run v${activeRun.version} was cancelled`
                            : activeRun.status === "PAUSED"
                              ? `Research run v${activeRun.version} is paused at ${activeRun.stage}`
                              : `Researching · Stage: ${activeRun.stage}`}
                  </strong>
                </div>
                <div className="row" style={{ gap: 8 }}>
                  {(activeRun.status === "FAILED" || activeRun.status === "CANCELLED") && (
                    <button type="button" className="btn btn-sm" onClick={() => setShowRevision(true)}>
                      Retry / New Revision
                    </button>
                  )}
                  <Link
                    href={`/sessions/${encodeURIComponent(sessionId)}/runs/${encodeURIComponent(activeRun.id)}`}
                    className={`btn btn-sm ${activeRun.status === "COMPLETE" || activeRun.status === "PARTIAL" ? "btn-primary" : ""}`}
                  >
                    <IconFileText size={13} />
                    <span>
                      {activeRun.status === "COMPLETE" || activeRun.status === "PARTIAL"
                        ? "Open Full Report & Evidence"
                        : "View Run Progress & Events"}
                    </span>
                  </Link>
                </div>
              </div>

              {(activeRun.status === "QUEUED" || activeRun.status === "RUNNING") && (
                <div className="small muted">
                  {workerTasks.length > 0
                    ? `Worker tasks: ${workerTasks.filter((t) => t.status === "SUCCEEDED").length}/${workerTasks.length} completed · ${runEvents.length} committed events.`
                    : `Queued for durable worker execution · ${runEvents.length} committed events.`}
                </div>
              )}

              {(activeRun.status === "FAILED" || activeRun.status === "CANCELLED") && (
                <div className="small" style={{ color: "var(--neg-fg)" }}>
                  {(() => {
                    const errEv = [...runEvents].reverse().find((ev) => {
                      const p = ev.payload as Record<string, unknown> | undefined;
                      return Boolean(p?.message || p?.error || p?.reason || ev.event_type.includes("fail"));
                    });
                    const p = (errEv?.payload ?? {}) as Record<string, unknown>;
                    const detail = p.message ?? p.error ?? p.reason;
                    return detail
                      ? String(detail)
                      : "The run stopped before completing verification. Open the run progress view for event details or start a new revision.";
                  })()}
                </div>
              )}
            </section>
          ) : messages.length > 0 ? (
            <div className="banner banner-info" style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
              <span>
                <strong>Quick Q&amp;A session</strong> — No structured allocation report has been run in this session yet.
              </span>
              <button type="button" className="btn btn-sm" onClick={() => setShowRevision(true)}>
                Start Structured Scan
              </button>
            </div>
          ) : null}

          {!sessionLoading && !sessionLoadError && messages.length === 0 ? (
            <div className="banner banner-info">
              <strong>{activeRun ? "No follow-up messages yet" : "No messages or research runs yet"}</strong>
              <span>
                {activeRun
                  ? "Ask a follow-up question below about the research run above, or open the full report."
                  : "Ask a stock question below, or click New revision above to run a structured allocation scan."}
              </span>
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
              const isOpen = openTraces[m.id] ?? showBrain;

              return (
                <article key={m.id} className="chat-msg-assistant">
                  <div className="chat-avatar" aria-hidden="true">
                    OV
                  </div>
                  <div className="chat-assistant-content">
                    <div className="row" style={{ gap: 8 }}>
                      <strong style={{ fontSize: 13 }}>Outvis</strong>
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

                    <FormattedReply text={m.content} />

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
                        <button
                          key={evId}
                          type="button"
                          className="citation-chip mono"
                          onClick={(e) => inspectEvidence(evId, e.currentTarget)}
                          title="Inspect persisted source evidence record"
                        >
                          {evId}
                        </button>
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
                OV
              </div>
              <div className="chat-assistant-content">
                <div className="row" style={{ gap: 8 }}>
                  <strong style={{ fontSize: 13 }}>Outvis</strong>
                  <Badge
                    label={
                      chatPending
                        ? "Live Upstox + Nemotron"
                        : mode === "live"
                          ? `Worker · ${activeRun?.stage ?? "RUNNING"}`
                          : "Synthetic replay running"
                    }
                    tone="warning"
                  />
                </div>
                <div className="reasoning-box" style={{ borderColor: "var(--accent-border)" }}>
                  <div className="reasoning-toggle" style={{ cursor: "default" }}>
                    <span className="row" style={{ gap: 8 }}>
                      <span className="pulse-dot" aria-hidden="true" />
                      <span>
                        {chatPending
                          ? "Fetching live NSE/BSE quotes from Upstox and generating grounded AI analysis…"
                          : mode === "live"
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

        <AnimatePresence>
          {inspectedEvidence && (
            <m.div
              key="evidence-dialog-backdrop"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              role="dialog"
              aria-modal="true"
              aria-label="Evidence record inspector"
              style={{
                position: "fixed",
                inset: 0,
                background: "rgba(9, 9, 13, 0.45)",
                zIndex: 140,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                padding: 20,
              }}
            >
              <m.div
                initial={{ opacity: 0, y: 8, scale: 0.98 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 6, scale: 0.98 }}
                className="card stack"
                style={{ maxWidth: 540, width: "100%", padding: 22 }}
              >
                <div className="row-between">
                  <strong style={{ fontSize: 15 }}>Source Evidence Record</strong>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={closeEvidenceModal}
                  >
                    Close (Esc)
                  </button>
                </div>
                {inspectedEvidence.loading ? (
                  <p className="small muted">Loading evidence metadata…</p>
                ) : inspectedEvidence.error ? (
                  <div className="banner banner-negative" role="alert">
                    <span>{inspectedEvidence.error}</span>
                  </div>
                ) : inspectedEvidence.data ? (
                  <div className="stack small" style={{ gap: 8 }}>
                    <div>
                      <strong>Evidence ID:</strong> <span className="mono">{inspectedEvidence.data.evidence_id}</span>
                    </div>
                    <div>
                      <strong>Source:</strong> <span className="mono">{inspectedEvidence.data.source_id}</span>
                    </div>
                    <div>
                      <strong>Retrieved At:</strong> {formatTimestamp(inspectedEvidence.data.retrieved_at)}
                    </div>
                    <div>
                      <strong>Locator:</strong> <span className="mono" style={{ wordBreak: "break-all" }}>{inspectedEvidence.data.locator}</span>
                    </div>
                    <div>
                      <strong>Digest:</strong> <span className="mono">{inspectedEvidence.data.digest}</span>
                    </div>
                    {inspectedEvidence.data.rights && (
                      <div>
                        <strong>Rights:</strong>{" "}
                        <span className="mono">
                          local_model={String(inspectedEvidence.data.rights.local_model)} · hosted_model={String(inspectedEvidence.data.rights.hosted_model)}
                        </span>
                      </div>
                    )}
                  </div>
                ) : null}
              </m.div>
            </m.div>
          )}
        </AnimatePresence>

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
              {attachedDocs.length > 0 && (
                <section className="ai-env-doc-strip" aria-label="Attached local documents">
                  {attachedDocs.map((doc) => (
                    <div key={doc.id} className="ai-env-doc-chip">
                      <IconFileText size={13} style={{ color: "var(--accent)", flexShrink: 0 }} />
                      <div className="ai-env-doc-meta">
                        <strong>{doc.name}</strong>
                        <span>{doc.previewNote}</span>
                      </div>
                      <button
                        type="button"
                        className="ai-env-doc-remove"
                        onClick={() => setAttachedDocs((prev) => prev.filter((d) => d.id !== doc.id))}
                        aria-label={`Remove ${doc.name}`}
                      >
                        <IconX size={12} />
                      </button>
                    </div>
                  ))}
                </section>
              )}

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
                    : "Ask a follow-up, attach a PDF report, or explore risks & allocations…"
                }
                rows={2}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    if ((composerText.trim() || attachedDocs.length > 0) && !submitting) {
                      e.currentTarget.form?.requestSubmit();
                    }
                  }
                }}
              />
              <div className="row-between">
                <div className="row" style={{ gap: 8 }}>
                  <input
                    ref={fileInputRef}
                    type="file"
                    multiple
                    accept=".pdf,.txt,.csv,.md,.json"
                    onChange={handleFilePick}
                    className="sr-only"
                    aria-label="Upload PDF or document from your computer"
                  />
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => fileInputRef.current?.click()}
                    disabled={docLoading}
                  >
                    <IconPaperclip size={13} />
                    <span>{docLoading ? "Reading…" : "Upload PDF / Doc"}</span>
                  </button>
                </div>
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
                    disabled={submitting || (!composerText.trim() && attachedDocs.length === 0)}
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
    </div>
  );
}
