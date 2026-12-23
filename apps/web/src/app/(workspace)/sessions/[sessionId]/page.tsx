"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { parseApiError } from "@/api/client-wrapper/errors";
import type { MessageResult } from "@/api/client-wrapper/types";
import { IntakeForm } from "@/components/intake/IntakeForm";

export default function SessionPage() {
  const params = useParams<{ sessionId: string }>();
  const sessionId = decodeURIComponent(params.sessionId);
  const [text, setText] = useState("");
  const [messages, setMessages] = useState<MessageResult[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  const sendMessage = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!text.trim()) return;
    setSending(true);
    setError(null);
    try {
      const client = createApiClient();
      const res = await client.POST("/api/v1/sessions/{session_id}/messages", {
        params: { path: { session_id: sessionId } },
        body: { text: text.trim() },
      });
      if (res.data) {
        setMessages((prev) => [...prev, res.data]);
        setText("");
      } else {
        const parsed = parseApiError(res.error, res.response?.status ?? 0);
        setError(`${parsed.code}: ${parsed.message}`);
      }
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="stack">
      <div className="row-between">
        <div>
          <p className="small muted">
            <Link href="/history">History</Link> / Session <span className="mono">{sessionId.slice(0, 8)}</span>
          </p>
          <h1>Research Session</h1>
        </div>
      </div>

      <section className="card stack" aria-labelledby="followup-heading">
        <h2 id="followup-heading">Follow-up Messages</h2>
        {error && (
          <div className="banner banner-negative" role="alert">
            <span>{error}</span>
          </div>
        )}
        {messages.length === 0 ? (
          <p className="muted small">
            Ask a follow-up question or note an investigation request for this session. Recorded via{" "}
            <span className="mono">POST /api/v1/sessions/{`{session_id}`}/messages</span>.
          </p>
        ) : (
          <ul className="event-list">
            {messages.map((m) => (
              <li key={m.id} className="event-item">
                <span className="event-seq">MSG</span>
                <div>{m.text}</div>
                <span className="muted small">{m.status}</span>
              </li>
            ))}
          </ul>
        )}
        <form className="row" onSubmit={sendMessage}>
          <label htmlFor="followup-input" className="sr-only">
            Follow-up message
          </label>
          <input
            id="followup-input"
            className="input"
            style={{ flex: 1, minWidth: 220 }}
            placeholder="Ask a follow-up question about candidates, risks, or constraints..."
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <button type="submit" className="btn btn-primary" disabled={sending || !text.trim()}>
            {sending ? "Sending..." : "Send"}
          </button>
        </form>
      </section>

      <section className="card stack" aria-labelledby="revision-heading">
        <h2 id="revision-heading">Run New Research Revision</h2>
        <p className="small muted">Original reports remain immutable when launching a new run in this session.</p>
        <IntakeForm existingSessionId={sessionId} />
      </section>
    </div>
  );
}
