"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { parseApiError } from "@/api/client-wrapper/errors";
import type { Run } from "@/api/client-wrapper/types";
import { IntakeForm } from "@/components/intake/IntakeForm";
import { Badge } from "@/components/ui/Badge";
import { IconArrowUp, IconCopy, IconFileText, IconPlus } from "@/components/ui/Icons";
import { type DemoChatMessage, demoAdapter } from "@/lib/demo-adapter";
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

export default function SessionPage() {
  const params = useParams<{ sessionId: string }>();
  const sessionId = decodeURIComponent(params.sessionId);
  const { mode, sessions } = useWorkspace();
  const [messages, setMessages] = useState<DemoChatMessage[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [sessionTitle, setSessionTitle] = useState("Research Session");
  const [composerText, setComposerText] = useState("");
  const [sending, setSending] = useState(false);
  const [showRevision, setShowRevision] = useState(false);
  const [statusNote, setStatusNote] = useState<string | null>(null);

  const loadSession = useCallback(async () => {
    if (mode === "demo") {
      const s = demoAdapter.getSession(sessionId);
      if (s) setSessionTitle(s.title);
      setMessages(demoAdapter.getMessages(sessionId));
      setRuns(demoAdapter.listSessionRuns(sessionId));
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
        setRuns(rData.items ?? []);
      }
    } catch {
      // Keep current state on transient poll error
    }
  }, [mode, sessionId, sessions]);

  useEffect(() => {
    loadSession();
  }, [loadSession]);

  // Poll briefly in integrated mode so worker follow-up replies appear automatically.
  useEffect(() => {
    if (mode !== "live") return;
    const timer = window.setInterval(() => {
      loadSession();
    }, 1500);
    return () => window.clearInterval(timer);
  }, [mode, loadSession]);

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const content = composerText.trim();
    if (!content) return;
    setSending(true);
    setStatusNote(null);
    try {
      if (mode === "demo") {
        demoAdapter.postMessage(sessionId, content);
        setComposerText("");
        loadSession();
        return;
      }

      const client = createApiClient();
      const res = await client.POST("/api/v1/sessions/{session_id}/messages", {
        params: { path: { session_id: sessionId } },
        body: { text: content, parent_run_id: runs[0]?.id ?? null },
      });
      if (!res.data) {
        const parsed = parseApiError(res.error, res.response.status);
        setStatusNote(`${parsed.code}: ${parsed.message}`);
        return;
      }
      setComposerText("");
      setStatusNote("Follow-up persisted to PostgreSQL and queued for the durable worker.");
      loadSession();
    } catch (err) {
      const parsed = parseApiError(err, 0);
      setStatusNote(`${parsed.code}: ${parsed.message}`);
    } finally {
      setSending(false);
    }
  };

  const copyText = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setStatusNote("Copied response text to clipboard.");
    } catch {
      setStatusNote("Clipboard unavailable in this browser context.");
    }
  };

  return (
    <div className="content-narrow stack-lg">
      <div className="row-between">
        <div className="stack" style={{ gap: 2 }}>
          <h1>{sessionTitle}</h1>
          <span className="small muted mono">{sessionId}</span>
        </div>
        <div className="row">
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setShowRevision((v) => !v)}
          >
            <IconPlus size={14} />
            <span>{showRevision ? "Hide revision form" : "New revision run"}</span>
          </button>
        </div>
      </div>

      {runs.length > 0 && (
        <div className="row" style={{ gap: 8 }}>
          {runs.map((r) => {
            const meta = runStatusMeta(r.status);
            return (
              <Link
                key={r.id}
                href={`/sessions/${encodeURIComponent(sessionId)}/runs/${encodeURIComponent(r.id)}`}
                className="citation-chip"
              >
                <IconFileText size={13} />
                <span>Run v{r.version}</span>
                <Badge label={meta.label} tone={meta.tone} />
              </Link>
            );
          })}
        </div>
      )}

      {showRevision && (
        <section className="card" aria-label="Start a new revision run">
          <div className="card-header">
            <div>
              <h2>New research revision</h2>
              <p className="small muted">Preserves prior reports while starting a revised snapshot.</p>
            </div>
          </div>
          <IntakeForm compact existingSessionId={sessionId} parentRunId={runs[0]?.id} />
        </section>
      )}

      <section className="card stack-lg" aria-label="Research conversation">
        {messages.length === 0 ? (
          <div className="banner banner-info">
            <strong>No messages yet in this session</strong>
            <span>Ask a follow-up question below or launch a revision run above.</span>
          </div>
        ) : (
          <div className="chat-thread">
            {messages.map((m) =>
              m.role === "user" ? (
                <div key={m.id} className="chat-user-bubble">
                  <p>{m.content}</p>
                  <div className="small muted" style={{ marginTop: 4, textAlign: "right", fontSize: 11 }}>
                    {formatTimestamp(m.createdAt)}
                  </div>
                </div>
              ) : (
                <article key={m.id} className="chat-assistant-block">
                  <div className="row" style={{ gap: 8 }}>
                    <strong style={{ fontSize: 12.5 }}>Research Assistant</strong>
                    {m.synthetic && <Badge label="Synthetic" tone="warning" />}
                    <span className="small muted">{formatTimestamp(m.createdAt)}</span>
                  </div>
                  <p>{m.content}</p>
                  <div className="row" style={{ gap: 6, marginTop: 2 }}>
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
                </article>
              ),
            )}
          </div>
        )}

        {statusNote && (
          <div className="banner banner-info" role="status">
            <span>{statusNote}</span>
          </div>
        )}

        <form onSubmit={handleSend} className="composer-pill">
          <label htmlFor="followup-input" className="sr-only">
            Ask a follow-up research question
          </label>
          <textarea
            id="followup-input"
            className="composer-input"
            value={composerText}
            onChange={(e) => setComposerText(e.target.value)}
            placeholder="Ask a follow-up about candidates, stale data, risks, or allocation…"
            rows={2}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                if (composerText.trim() && !sending) {
                  e.currentTarget.form?.requestSubmit();
                }
              }
            }}
          />
          <div className="row-between">
            <span className="small muted">
              {mode === "demo"
                ? "Local demo follow-up (recorded in browser state)"
                : "Persisted to PostgreSQL & answered by the durable worker gateway"}
            </span>
            <button
              type="submit"
              className="composer-send-btn"
              disabled={sending || !composerText.trim()}
              aria-label="Send follow-up message"
            >
              <IconArrowUp size={16} />
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
