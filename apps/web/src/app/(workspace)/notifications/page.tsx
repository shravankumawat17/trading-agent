"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import {
  IconBell,
  IconExternalLink,
  IconRefresh,
  IconSearch,
  IconSparkles,
} from "@/components/ui/Icons";
import { formatInr, formatTimestamp } from "@/lib/format";
import {
  type NotificationCategory,
  type NotificationItem,
  useNotifications,
} from "@/lib/use-notifications";
import { useWorkspace } from "@/lib/workspace-context";

const TABS: Array<{ id: "all" | NotificationCategory; label: string }> = [
  { id: "all", label: "All Messages" },
  { id: "ai_brief", label: "AI Market Briefs" },
  { id: "fluctuation", label: "Live Fluctuations" },
  { id: "news", label: "Important News" },
  { id: "ai_news", label: "AI & Tech News" },
];

const CATEGORY_LABELS: Record<NotificationCategory, string> = {
  ai_brief: "AI Brief",
  fluctuation: "Live Move",
  news: "Market News",
  ai_news: "AI & Tech",
};

function categoryTone(item: NotificationItem): "info" | "positive" | "negative" | "warning" | "neutral" {
  if (item.category === "ai_brief") return "info";
  if (item.direction === "up") return "positive";
  if (item.direction === "down") return "negative";
  if (item.category === "ai_news") return "warning";
  return "neutral";
}

export default function NotificationsPage() {
  const { mode } = useWorkspace();
  const {
    items,
    meta,
    loading,
    refreshing,
    generatingBrief,
    error,
    readIds,
    unreadCount,
    desktopEnabled,
    refresh,
    generateAiBrief,
    markRead,
    markAllRead,
    toggleDesktopAlerts,
  } = useNotifications();

  const [category, setCategory] = useState<"all" | NotificationCategory>("all");
  const [query, setQuery] = useState("");
  const [focusPrompt, setFocusPrompt] = useState("");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter((it) => {
      if (category !== "all" && it.category !== category) return false;
      if (!q) return true;
      return (
        it.title.toLowerCase().includes(q) ||
        it.summary.toLowerCase().includes(q) ||
        (it.symbol ?? "").toLowerCase().includes(q) ||
        it.source.toLowerCase().includes(q)
      );
    });
  }, [category, items, query]);

  const handleGenerateBrief = async (e: React.FormEvent) => {
    e.preventDefault();
    await generateAiBrief(focusPrompt);
    setFocusPrompt("");
  };

  return (
    <div className="content-narrow stack-lg">
      <div className="page-header">
        <div className="page-header-copy">
          <div className="row" style={{ gap: 10, flexWrap: "wrap" }}>
            <h1>Messages &amp; Market Pulse</h1>
            {unreadCount > 0 && <Badge label={`${unreadCount} unread`} tone="info" />}
            <Badge
              label={mode === "demo" ? "Synthetic Demo Feed" : "Live Market & RSS Feed"}
              tone={mode === "demo" ? "warning" : "positive"}
            />
          </div>
          <p className="small muted">
            Real-time stock &amp; index fluctuations, AI-synthesized market briefs, and free Indian market &amp; AI
            news alerts.
          </p>
        </div>
        <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className={`btn btn-sm ${desktopEnabled ? "btn-primary" : ""}`}
            onClick={toggleDesktopAlerts}
          >
            <IconBell size={14} />
            <span>{desktopEnabled ? "Desktop Alerts On" : "Enable Desktop Alerts"}</span>
          </button>
          {unreadCount > 0 && (
            <button type="button" className="btn btn-sm" onClick={markAllRead}>
              Mark All Read
            </button>
          )}
          <button type="button" className="btn btn-sm" onClick={refresh} disabled={refreshing}>
            <IconRefresh size={14} />
            <span>{refreshing ? "Refreshing…" : "Refresh Feed"}</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="banner banner-negative" role="alert">
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleGenerateBrief} className="card stack" style={{ gap: 10 }}>
        <div className="row-between" style={{ gap: 8, flexWrap: "wrap" }}>
          <div className="row" style={{ gap: 8 }}>
            <IconSparkles size={16} style={{ color: "var(--accent)" }} />
            <strong style={{ fontSize: 14 }}>Generate On-Demand AI Brief</strong>
          </div>
          <span className="small muted">
            AI Provider: <code>{meta?.ai_provider ?? (mode === "demo" ? "demo" : "local")}</code>
          </span>
        </div>
        <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
          <input
            type="text"
            className="input"
            style={{ flex: "1 1 260px" }}
            value={focusPrompt}
            onChange={(e) => setFocusPrompt(e.target.value)}
            placeholder="Optional focus (e.g. AI stocks, Nifty Bank, IT sector, RBI policy)…"
          />
          <button type="submit" className="btn btn-primary" disabled={generatingBrief}>
            <IconSparkles size={14} />
            <span>{generatingBrief ? "Synthesizing…" : "Send AI Brief"}</span>
          </button>
        </div>
      </form>

      <div className="row-between" style={{ gap: 12, flexWrap: "wrap" }}>
        <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
          {TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              className={`btn btn-sm ${category === tab.id ? "btn-primary" : ""}`}
              onClick={() => setCategory(tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div style={{ position: "relative", minWidth: 220, flex: "0 1 280px" }}>
          <IconSearch
            size={14}
            style={{
              position: "absolute",
              left: 10,
              top: "50%",
              transform: "translateY(-50%)",
              color: "var(--text-muted)",
              pointerEvents: "none",
            }}
          />
          <input
            type="search"
            className="input"
            style={{ paddingLeft: 32, width: "100%" }}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter alerts, tickers, news…"
            aria-label="Filter notifications"
          />
        </div>
      </div>

      {loading && filtered.length === 0 ? (
        <div className="card">
          <p className="small muted" style={{ margin: 0 }}>
            Fetching live stock moves, AI briefs, and market news…
          </p>
        </div>
      ) : filtered.length === 0 ? (
        <div className="card">
          <p className="small muted" style={{ margin: 0 }}>
            No messages match your current filter.
          </p>
        </div>
      ) : (
        <div className="stack" style={{ gap: 10 }}>
          {filtered.map((item) => {
            const isUnread = !readIds.has(item.id);
            return (
              <article
                key={item.id}
                className="card"
                style={{
                  borderLeft: isUnread ? "3px solid var(--accent)" : undefined,
                }}
              >
                <div className="row-between" style={{ gap: 10, flexWrap: "wrap", marginBottom: 6 }}>
                  <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                    <Badge label={CATEGORY_LABELS[item.category]} tone={categoryTone(item)} />
                    {item.symbol && (
                      <span className="mono" style={{ fontSize: 12, fontWeight: 700 }}>
                        {item.symbol}
                      </span>
                    )}
                    {item.price_inr && (
                      <span className="mono small muted">{formatInr(item.price_inr)}</span>
                    )}
                    {typeof item.change_pct === "number" && (
                      <Badge
                        label={`${item.change_pct >= 0 ? "+" : ""}${item.change_pct.toFixed(2)}%`}
                        tone={item.change_pct > 0 ? "positive" : item.change_pct < 0 ? "negative" : "neutral"}
                      />
                    )}
                    {isUnread && <Badge label="New" tone="info" />}
                  </div>
                  <div className="row" style={{ gap: 8 }}>
                    {isUnread && (
                      <button
                        type="button"
                        className="btn btn-sm btn-ghost"
                        onClick={() => markRead(item.id)}
                      >
                        Mark read
                      </button>
                    )}
                    <span className="small muted">{formatTimestamp(item.published_at)}</span>
                  </div>
                </div>

                <h2 style={{ fontSize: 15, margin: "0 0 6px", lineHeight: 1.35 }}>{item.title}</h2>
                <p className="small" style={{ margin: "0 0 10px", lineHeight: 1.5, color: "var(--text-secondary)" }}>
                  {item.summary}
                </p>

                <div className="row-between" style={{ gap: 10, flexWrap: "wrap" }}>
                  <span className="small muted">Source: {item.source}</span>
                  <div className="row" style={{ gap: 12 }}>
                    {item.instrument_id && (
                      <Link
                        href={`/assets/${encodeURIComponent(item.instrument_id)}`}
                        className="small"
                        style={{ color: "var(--accent)", fontWeight: 600 }}
                      >
                        Open in Market Explorer →
                      </Link>
                    )}
                    {item.url && (
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="small row"
                        style={{ color: "var(--accent)", fontWeight: 600, gap: 4 }}
                      >
                        <span>Read Source</span>
                        <IconExternalLink size={12} />
                      </a>
                    )}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}

      <div className="card stack" style={{ gap: 6, background: "var(--bg-subtle)" }}>
        <strong style={{ fontSize: 13 }}>Free Data &amp; Optional News APIs</strong>
        <p className="small muted" style={{ margin: 0, lineHeight: 1.5 }}>
          Out of the box, this feed uses <strong>free, zero-key public sources</strong>: Yahoo Finance{" "}
          <code>.NS</code> live quotes for Nifty/Sensex &amp; NSE large-caps, Economic Times &amp; Google News RSS
          for Indian market &amp; AI headlines, and your configured AI model gateway (
          <code>{meta?.ai_provider ?? "fake"}</code>). If you want extra headline coverage, you can optionally add a
          free-tier <code>FINNHUB_API_KEY</code> (finnhub.io) or <code>GNEWS_API_KEY</code> (gnews.io) to your local{" "}
          <code>.env</code> file.
        </p>
      </div>
    </div>
  );
}
