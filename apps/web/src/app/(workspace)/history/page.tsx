"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { parseApiError } from "@/api/client-wrapper/errors";
import type { Session } from "@/api/client-wrapper/types";
import { formatTimestamp } from "@/lib/format";

export default function HistoryPage() {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const client = createApiClient();
        const res = await client.GET("/api/v1/sessions");
        if (res.data) {
          setSessions(res.data.items);
        } else {
          const parsed = parseApiError(res.error, res.response?.status ?? 0);
          setError(`${parsed.code}: ${parsed.message}`);
        }
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const filtered = sessions.filter((s) => s.title.toLowerCase().includes(filter.trim().toLowerCase()));

  return (
    <div className="stack">
      <div className="row-between">
        <div>
          <h1>Session History</h1>
          <p className="muted">Browse saved research sessions returned by the backend API.</p>
        </div>
        <Link href="/" className="btn btn-primary btn-sm">
          New Research
        </Link>
      </div>

      {error && (
        <div className="banner banner-negative" role="alert">
          <span>{error}</span>
        </div>
      )}

      <div className="card stack">
        <div className="field">
          <label htmlFor="history-filter">Filter sessions by title</label>
          <input
            id="history-filter"
            className="input"
            placeholder="Search sessions..."
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
        </div>
        <div className="table-wrap">
          <table>
            <caption className="sr-only">Saved research sessions</caption>
            <thead>
              <tr>
                <th>Title</th>
                <th>Session ID</th>
                <th>Created (IST)</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={4} className="muted">
                    Loading sessions...
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={4} className="muted">
                    No sessions match.
                  </td>
                </tr>
              ) : (
                filtered.map((s) => (
                  <tr key={s.id}>
                    <td>{s.title}</td>
                    <td className="mono small">{s.id.slice(0, 8)}</td>
                    <td>{formatTimestamp(s.created_at)}</td>
                    <td>
                      <Link href={`/sessions/${encodeURIComponent(s.id)}`}>Open</Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
