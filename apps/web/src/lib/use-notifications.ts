"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useWorkspace } from "@/lib/workspace-context";

export type NotificationCategory = "fluctuation" | "ai_brief" | "news" | "ai_news";
export type NotificationSeverity = "high" | "medium" | "info";
export type NotificationDirection = "up" | "down" | "neutral";

export interface NotificationItem {
  id: string;
  category: NotificationCategory;
  severity: NotificationSeverity;
  direction: NotificationDirection;
  title: string;
  summary: string;
  symbol?: string | null;
  instrument_id?: string | null;
  price_inr?: string | null;
  change_pct?: number | null;
  source: string;
  url?: string | null;
  published_at: string;
}

export interface NotificationFeedMeta {
  generated_at: string;
  sources: string[];
  ai_provider: string;
  has_news_api: boolean;
  news_api_provider: string | null;
}

const READ_STORAGE_KEY = "ira-notif-read-v1";
const DESKTOP_STORAGE_KEY = "ira-notif-desktop-v1";
const POLL_INTERVAL_MS = 180_000;

function getDemoNotifications(): { items: NotificationItem[]; meta: NotificationFeedMeta } {
  const now = new Date();
  const ago = (mins: number) => new Date(now.getTime() - mins * 60_000).toISOString();
  return {
    items: [
      {
        id: "demo-ai-brief-1",
        category: "ai_brief",
        severity: "high",
        direction: "up",
        title: "AI Market & News Pulse (Synthetic Demo)",
        summary:
          "EQ-A gained +2.21% on steady volume while EQ-D held firm. AI & semiconductor momentum remains a key catalyst for Indian IT services. Connect the local backend for live NSE/BSE moves and RSS news.",
        symbol: "AI BRIEF",
        source: "RupeeLens AI (demo)",
        published_at: ago(2),
      },
      {
        id: "demo-fluct-eqa",
        category: "fluctuation",
        severity: "high",
        direction: "up",
        title: "EQ-A gained +2.21% (INR 925.00)",
        summary: "Synthetic Benchmark Equity A moved +2.21% from INR 905.00 to INR 925.00.",
        symbol: "EQ-A",
        instrument_id: "EQ-A",
        price_inr: "925.00",
        change_pct: 2.21,
        source: "Synthetic Fixture",
        published_at: ago(6),
      },
      {
        id: "demo-fluct-eqd",
        category: "fluctuation",
        severity: "medium",
        direction: "down",
        title: "EQ-D slipped -0.85% (INR 1,200.00)",
        summary: "Synthetic Equity D moved -0.85% in simulated intraday trading.",
        symbol: "EQ-D",
        instrument_id: "EQ-D",
        price_inr: "1200.00",
        change_pct: -0.85,
        source: "Synthetic Fixture",
        published_at: ago(14),
      },
      {
        id: "demo-ai-news-1",
        category: "ai_news",
        severity: "medium",
        direction: "up",
        title: "Enterprise AI adoption accelerates across Indian IT & cloud infrastructure",
        summary:
          "Demo AI & Tech headline: Indian enterprise IT firms report stronger deal pipelines for agentic AI workflows.",
        symbol: "AI & TECH",
        source: "Demo Feed",
        published_at: ago(28),
      },
      {
        id: "demo-news-1",
        category: "news",
        severity: "info",
        direction: "neutral",
        title: "RBI liquidity stance and Nifty 50 sector rotation in focus",
        summary:
          "Demo market headline: Banking and capital goods remain in focus ahead of upcoming macro prints.",
        symbol: "MARKET",
        source: "Demo Feed",
        published_at: ago(45),
      },
    ],
    meta: {
      generated_at: now.toISOString(),
      sources: ["RupeeLens AI (demo)", "Synthetic Fixture", "Demo Feed"],
      ai_provider: "demo",
      has_news_api: false,
      news_api_provider: null,
    },
  };
}

function loadReadSet(): Set<string> {
  if (typeof window === "undefined") return new Set();
  try {
    const raw = window.localStorage.getItem(READ_STORAGE_KEY);
    if (!raw) return new Set();
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? new Set(parsed.filter((x) => typeof x === "string")) : new Set();
  } catch {
    return new Set();
  }
}

function saveReadSet(ids: Set<string>): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(READ_STORAGE_KEY, JSON.stringify(Array.from(ids).slice(-200)));
  } catch {
    // ignore storage errors
  }
}

export function useNotifications() {
  const { mode } = useWorkspace();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [meta, setMeta] = useState<NotificationFeedMeta | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [generatingBrief, setGeneratingBrief] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [readIds, setReadIds] = useState<Set<string>>(() => loadReadSet());
  const [desktopEnabled, setDesktopEnabled] = useState<boolean>(false);
  const seenIdsRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    if (typeof window === "undefined") return;
    setDesktopEnabled(window.localStorage.getItem(DESKTOP_STORAGE_KEY) === "1");
  }, []);

  const maybeNotifyDesktop = useCallback(
    (incoming: NotificationItem[]) => {
      if (!desktopEnabled || typeof window === "undefined" || !("Notification" in window)) return;
      if (window.Notification.permission !== "granted") return;

      for (const item of incoming) {
        if (seenIdsRef.current.has(item.id)) continue;
        seenIdsRef.current.add(item.id);
        if (item.severity === "high" && !readIds.has(item.id)) {
          new window.Notification(item.title, { body: item.summary });
          break;
        }
      }
    },
    [desktopEnabled, readIds],
  );

  const fetchFeed = useCallback(
    async (forceRefresh = false) => {
      if (mode === "checking") return;
      if (forceRefresh) setRefreshing(true);
      else setLoading((prev) => (items.length === 0 ? true : prev));
      setError(null);

      if (mode === "demo") {
        const demo = getDemoNotifications();
        setItems(demo.items);
        setMeta(demo.meta);
        setLoading(false);
        setRefreshing(false);
        return;
      }

      try {
        const res = await fetch(
          `/api/v1/notifications?category=all&limit=40&refresh=${forceRefresh ? "true" : "false"}`,
          { cache: "no-store" },
        );
        if (!res.ok) {
          setError(`Unable to load live feed (HTTP ${res.status}).`);
        } else {
          const data = (await res.json()) as NotificationFeedMeta & { items: NotificationItem[] };
          const nextItems = Array.isArray(data.items) ? data.items : [];
          setItems(nextItems);
          setMeta({
            generated_at: data.generated_at,
            sources: data.sources ?? [],
            ai_provider: data.ai_provider ?? "fake",
            has_news_api: Boolean(data.has_news_api),
            news_api_provider: data.news_api_provider ?? null,
          });
          if (seenIdsRef.current.size === 0) {
            for (const it of nextItems) seenIdsRef.current.add(it.id);
          } else {
            maybeNotifyDesktop(nextItems);
          }
        }
      } catch {
        setError("Backend unreachable while loading market alerts & news.");
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [items.length, maybeNotifyDesktop, mode],
  );

  useEffect(() => {
    fetchFeed(false);
    if (mode !== "live") return;
    const timer = window.setInterval(() => {
      fetchFeed(false);
    }, POLL_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [fetchFeed, mode]);

  const generateAiBrief = useCallback(
    async (focus?: string) => {
      setGeneratingBrief(true);
      setError(null);
      try {
        if (mode === "demo") {
          const nowIso = new Date().toISOString();
          const brief: NotificationItem = {
            id: `demo-ai-brief-${Date.now()}`,
            category: "ai_brief",
            severity: "high",
            direction: "neutral",
            title: focus?.trim() ? `AI Brief · ${focus.trim()}` : "AI Market & News Pulse (Demo)",
            summary:
              "Synthetic AI Brief: EQ-A (+2.21%) leads fixture movers. Connect the local backend with NVIDIA_API_KEY or Ollama for live NSE/BSE + RSS synthesis.",
            symbol: "AI BRIEF",
            source: "RupeeLens AI (demo)",
            published_at: nowIso,
          };
          setItems((prev) => [brief, ...prev]);
          return brief;
        }

        const res = await fetch("/api/v1/notifications/ai-brief", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ focus: focus?.trim() || null }),
        });
        if (!res.ok) {
          setError(`Failed to generate AI brief (HTTP ${res.status}).`);
          return null;
        }
        const brief = (await res.json()) as NotificationItem;
        setItems((prev) => [brief, ...prev.filter((x) => x.id !== brief.id)]);
        return brief;
      } catch {
        setError("Failed to reach backend for AI brief.");
        return null;
      } finally {
        setGeneratingBrief(false);
      }
    },
    [mode],
  );

  const markRead = useCallback((id: string) => {
    setReadIds((prev) => {
      if (prev.has(id)) return prev;
      const next = new Set(prev);
      next.add(id);
      saveReadSet(next);
      return next;
    });
  }, []);

  const markAllRead = useCallback(() => {
    setReadIds((prev) => {
      const next = new Set(prev);
      for (const it of items) next.add(it.id);
      saveReadSet(next);
      return next;
    });
  }, [items]);

  const toggleDesktopAlerts = useCallback(async () => {
    if (typeof window === "undefined" || !("Notification" in window)) {
      setError("Desktop notifications are not supported in this browser.");
      return;
    }
    if (desktopEnabled) {
      setDesktopEnabled(false);
      window.localStorage.setItem(DESKTOP_STORAGE_KEY, "0");
      return;
    }
    const perm =
      window.Notification.permission === "granted"
        ? "granted"
        : await window.Notification.requestPermission();
    if (perm === "granted") {
      setDesktopEnabled(true);
      window.localStorage.setItem(DESKTOP_STORAGE_KEY, "1");
    } else {
      setError("Browser notification permission was denied.");
    }
  }, [desktopEnabled]);

  const unreadCount = useMemo(
    () => items.reduce((acc, it) => (readIds.has(it.id) ? acc : acc + 1), 0),
    [items, readIds],
  );

  return {
    items,
    meta,
    loading,
    refreshing,
    generatingBrief,
    error,
    readIds,
    unreadCount,
    desktopEnabled,
    refresh: () => fetchFeed(true),
    generateAiBrief,
    markRead,
    markAllRead,
    toggleDesktopAlerts,
  };
}
