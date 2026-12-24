"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import { IconChevronRight, IconPlus, IconSearch } from "@/components/ui/Icons";
import { formatTimestamp } from "@/lib/format";
import { useWorkspace } from "@/lib/workspace-context";

export default function HistoryPage() {
  const { sessions, sessionsLoading, mode, connectionState } = useWorkspace();
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return sessions;
    return sessions.filter((s) => s.title.toLowerCase().includes(q) || s.id.toLowerCase().includes(q));
  }, [sessions, query]);

  return (
    <div className="content-narrow stack-lg">
      <div className="page-header">
        <div className="page-header-copy">
          <h1>Session History</h1>
          <p className="small muted">Search saved research sessions and resume conversations or reports.</p>
        </div>
        <div className="page-actions">
          <Link href="/research" className="btn btn-primary btn-sm">
            <IconPlus size={14} />
            <span>New Research</span>
          </Link>
        </div>
      </div>

      <div style={{ position: "relative" }}>
        <IconSearch
          size={15}
          style={{ position: "absolute", left: 12, top: "50%", transform: "translateY(-50%)", color: "var(--text-muted)" }}
        />
        <input
          type="search"
          className="input"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search sessions by title or ID…"
          aria-label="Search saved sessions"
          style={{ paddingLeft: 36 }}
        />
      </div>

      <section className="card stack" aria-label="Saved research sessions">
        {sessionsLoading || connectionState === "checking" ? (
          <div className="banner banner-info" role="status">
            <strong>Loading saved sessions…</strong>
            <span>Fetching your research history from the backend.</span>
          </div>
        ) : filtered.length === 0 ? (
          <p className="muted small" style={{ textAlign: "center", padding: 20 }}>
            {sessions.length === 0
              ? "No saved research sessions yet. Start a new research request to begin."
              : "No saved sessions match your search."}
          </p>
        ) : (
          <div className="stack" style={{ gap: 8 }}>
            {filtered.map((s) => (
              <Link
                key={s.id}
                href={`/sessions/${encodeURIComponent(s.id)}`}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "12px 14px",
                  borderRadius: "var(--radius-sm)",
                  border: "1px solid var(--border)",
                  background: "var(--bg-surface)",
                  color: "var(--text-primary)",
                  textDecoration: "none",
                  gap: 12,
                }}
              >
                <div className="stack" style={{ gap: 2, minWidth: 0 }}>
                  <strong style={{ fontSize: 14 }}>{s.title}</strong>
                  <span className="small muted">
                    Created {formatTimestamp(s.created_at)}
                  </span>
                </div>
                <div className="row">
                  <Badge
                    label={connectionState === "connected_live" ? "Saved" : mode === "live" ? "API" : "Demo"}
                    tone={connectionState === "connected_live" ? "positive" : mode === "live" ? "info" : "warning"}
                  />
                  <IconChevronRight size={16} style={{ color: "var(--text-muted)" }} />
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
