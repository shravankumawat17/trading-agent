"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import { IconBell, IconExternalLink, IconRefresh, IconSparkles } from "@/components/ui/Icons";
import { formatTimestamp } from "@/lib/format";
import {
  type NotificationCategory,
  type NotificationItem,
  useNotifications,
} from "@/lib/use-notifications";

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

export function NotificationBell() {
  const {
    items,
    loading,
    refreshing,
    readIds,
    unreadCount,
    refresh,
    markRead,
    markAllRead,
  } = useNotifications();
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState<"all" | NotificationCategory>("all");
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onMouseDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("mousedown", onMouseDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("mousedown", onMouseDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const visibleItems = useMemo(() => {
    const filtered = filter === "all" ? items : items.filter((it) => it.category === filter);
    return filtered.slice(0, 6);
  }, [filter, items]);

  return (
    <div ref={wrapRef} style={{ position: "relative" }}>
      <button
        type="button"
        className={`topnav-icon-btn ${open ? "active" : ""}`}
        aria-label={`Notifications and market alerts${unreadCount > 0 ? ` (${unreadCount} unread)` : ""}`}
        aria-expanded={open}
        aria-haspopup="dialog"
        title="Market Alerts & AI News"
        onClick={() => setOpen((v) => !v)}
        style={{ position: "relative" }}
      >
        <IconBell size={17} />
        {unreadCount > 0 && (
          <span
            aria-hidden="true"
            style={{
              position: "absolute",
              top: 2,
              right: 2,
              minWidth: 16,
              height: 16,
              padding: "0 4px",
              borderRadius: 999,
              background: "var(--accent)",
              color: "#fff",
              fontSize: 10,
              fontWeight: 700,
              lineHeight: "16px",
              textAlign: "center",
            }}
          >
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Market Alerts and AI News"
          className="card"
          style={{
            position: "absolute",
            right: 0,
            top: "calc(100% + 8px)",
            width: "min(400px, calc(100vw - 24px))",
            maxHeight: "76vh",
            display: "flex",
            flexDirection: "column",
            padding: 0,
            zIndex: 70,
            boxShadow: "0 18px 44px rgba(15, 23, 42, 0.18)",
            overflow: "hidden",
          }}
        >
          <div
            className="row-between"
            style={{
              padding: "12px 14px",
              borderBottom: "1px solid var(--border)",
              gap: 8,
            }}
          >
            <div className="row" style={{ gap: 8 }}>
              <IconSparkles size={15} style={{ color: "var(--accent)" }} />
              <strong style={{ fontSize: 13.5 }}>Alerts &amp; Market Pulse</strong>
              {unreadCount > 0 && <Badge label={`${unreadCount} new`} tone="info" />}
            </div>
            <div className="row" style={{ gap: 6 }}>
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                onClick={() => refresh()}
                disabled={refreshing}
                title="Refresh live quotes & news"
              >
                <IconRefresh size={13} />
              </button>
              {unreadCount > 0 && (
                <button type="button" className="btn btn-sm btn-ghost" onClick={markAllRead}>
                  Mark read
                </button>
              )}
            </div>
          </div>

          <div
            className="row"
            style={{
              padding: "8px 14px",
              gap: 6,
              borderBottom: "1px solid var(--border)",
              flexWrap: "wrap",
            }}
          >
            {(
              [
                { id: "all", label: "All" },
                { id: "fluctuation", label: "Moves" },
                { id: "ai_brief", label: "AI Brief" },
                { id: "news", label: "News" },
                { id: "ai_news", label: "AI & Tech" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                className={`btn btn-sm ${filter === tab.id ? "btn-primary" : "btn-ghost"}`}
                style={{ fontSize: 11.5, padding: "4px 9px" }}
                onClick={() => setFilter(tab.id)}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div style={{ overflowY: "auto", flex: 1 }}>
            {loading && visibleItems.length === 0 ? (
              <div className="small muted" style={{ padding: 16 }}>
                Loading live market moves &amp; news…
              </div>
            ) : visibleItems.length === 0 ? (
              <div className="small muted" style={{ padding: 16 }}>
                No alerts in this category yet.
              </div>
            ) : (
              visibleItems.map((item) => {
                const isUnread = !readIds.has(item.id);
                return (
                  <div
                    key={item.id}
                    style={{
                      padding: "11px 14px",
                      borderBottom: "1px solid var(--border)",
                      background: isUnread ? "var(--bg-subtle)" : "transparent",
                    }}
                  >
                    <div className="row-between" style={{ gap: 8, marginBottom: 4 }}>
                      <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                        {isUnread && (
                          <span
                            aria-hidden="true"
                            style={{
                              width: 7,
                              height: 7,
                              borderRadius: 999,
                              background: "var(--accent)",
                              display: "inline-block",
                            }}
                          />
                        )}
                        <Badge label={CATEGORY_LABELS[item.category]} tone={categoryTone(item)} />
                        {item.symbol && (
                          <span className="mono" style={{ fontSize: 11, fontWeight: 600 }}>
                            {item.symbol}
                          </span>
                        )}
                      </div>
                      <span className="small muted" style={{ fontSize: 11 }}>
                        {formatTimestamp(item.published_at)}
                      </span>
                    </div>

                    <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 3, lineHeight: 1.35 }}>
                      {item.title}
                    </div>
                    <p
                      className="small muted"
                      style={{
                        margin: 0,
                        lineHeight: 1.4,
                        display: "-webkit-box",
                        WebkitLineClamp: 2,
                        WebkitBoxOrient: "vertical",
                        overflow: "hidden",
                      }}
                    >
                      {item.summary}
                    </p>

                    <div className="row-between" style={{ marginTop: 6, gap: 8 }}>
                      <span className="small muted" style={{ fontSize: 11 }}>
                        {item.source}
                      </span>
                      <div className="row" style={{ gap: 8 }}>
                        {isUnread && (
                          <button
                            type="button"
                            className="btn btn-sm btn-ghost"
                            style={{ fontSize: 11, padding: "2px 6px" }}
                            onClick={() => markRead(item.id)}
                          >
                            Mark read
                          </button>
                        )}
                        {item.instrument_id && (
                          <Link
                            href={`/assets/${encodeURIComponent(item.instrument_id)}`}
                            className="small"
                            style={{ color: "var(--accent)", fontWeight: 600 }}
                            onClick={() => {
                              markRead(item.id);
                              setOpen(false);
                            }}
                          >
                            View Asset
                          </Link>
                        )}
                        {item.url && (
                          <a
                            href={item.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="small row"
                            style={{ color: "var(--text-secondary)", gap: 3 }}
                            onClick={() => markRead(item.id)}
                          >
                            <span>Source</span>
                            <IconExternalLink size={11} />
                          </a>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>

          <div
            style={{
              padding: "10px 14px",
              borderTop: "1px solid var(--border)",
              background: "var(--bg-subtle)",
              textAlign: "center",
            }}
          >
            <Link
              href="/notifications"
              className="small"
              style={{ color: "var(--accent)", fontWeight: 600 }}
              onClick={() => setOpen(false)}
            >
              Open Messages &amp; Alerts Center →
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
