"use client";

import { AnimatePresence } from "motion/react";
import * as m from "motion/react-m";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import {
  IconBriefcase,
  IconCompass,
  IconGrid,
  IconHistory,
  IconHome,
  IconMenu,
  IconMessage,
  IconPlus,
  IconRefresh,
  IconSettings,
  IconX,
} from "@/components/ui/Icons";
import { formatTimestamp } from "@/lib/format";
import { useWorkspace } from "@/lib/workspace-context";

function routeTitle(pathname: string): string {
  if (pathname.startsWith("/workspace")) return "Market Overview";
  if (pathname.startsWith("/research")) return "AI Research";
  if (pathname.startsWith("/portfolio")) return "Portfolio Ledger";
  if (pathname.startsWith("/assets")) return "Market Explorer";
  if (pathname.startsWith("/history")) return "Session History";
  if (pathname.startsWith("/settings")) return "Settings";
  if (pathname.includes("/runs/")) return "Research Allocation Report";
  if (pathname.startsWith("/sessions/")) return "AI Research Session";
  return "Workspace";
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [navOpen, setNavOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const toggleBtnRef = useRef<HTMLButtonElement>(null);
  const { mode, connectionState, health, sessions, sessionsLoading, connectionError, refreshSessions, setPreferredMode } = useWorkspace();

  const closeNav = useCallback(() => {
    setNavOpen(false);
    window.setTimeout(() => toggleBtnRef.current?.focus(), 0);
  }, []);

  useEffect(() => {
    if (!navOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeNav();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [closeNav, navOpen]);

  useEffect(() => {
    const theme = window.localStorage.getItem("ira-theme-v3");
    if (theme === "light" || theme === "dark") {
      document.documentElement.setAttribute("data-theme", theme);
    } else {
      document.documentElement.setAttribute("data-theme", "light");
    }
    const collapsed = window.localStorage.getItem("ira-sidebar-collapsed");
    if (collapsed === "1") {
      setSidebarCollapsed(true);
    }
    const density = window.localStorage.getItem("ira-density");
    if (density === "compact" || density === "comfortable") {
      document.documentElement.setAttribute("data-density", density);
    }
  }, []);

  if (pathname === "/") {
    return <>{children}</>;
  }

  const isUpstox = health?.data_provider === "upstox";

  const toggleSidebar = () => {
    if (typeof window !== "undefined" && window.innerWidth <= 960) {
      setNavOpen((v) => !v);
    } else {
      setSidebarCollapsed((prev) => {
        const next = !prev;
        try {
          window.localStorage.setItem("ira-sidebar-collapsed", next ? "1" : "0");
        } catch {
          // ignore storage errors
        }
        return next;
      });
    }
  };

  const badgeLabel =
    connectionState === "checking"
      ? "Checking connection…"
      : connectionState === "unavailable"
        ? "Backend Unavailable"
        : connectionState === "auth_required"
          ? `Upstox (${health?.upstox_status ?? "auth required"})`
          : connectionState === "connected_live"
            ? `Connected · ${isUpstox ? "Upstox" : (health?.data_provider ?? "local")}`
            : connectionState === "connected_fixture"
              ? "Fixture API · Synthetic"
              : "Demo · Synthetic Data";

  const badgeTone =
    connectionState === "checking"
      ? "neutral"
      : connectionState === "unavailable"
        ? "negative"
        : connectionState === "auth_required"
          ? "warning"
          : connectionState === "connected_live"
            ? "positive"
            : connectionState === "connected_fixture"
              ? "info"
              : "warning";

  const statusDotColor =
    connectionState === "checking"
      ? "var(--text-muted)"
      : connectionState === "unavailable"
        ? "var(--neg-fg)"
        : connectionState === "auth_required"
          ? "var(--warn-fg)"
          : connectionState === "connected_live"
            ? "var(--pos-fg)"
            : connectionState === "connected_fixture"
              ? "var(--text-secondary)"
              : "var(--accent)";
  const isChatRoute = pathname.startsWith("/sessions/") && !pathname.includes("/runs/");
  const explorerHref =
    mode === "demo"
      ? "/assets/EQ-A"
      : isUpstox
        ? "/assets/eq%3ANSE%3AINE002A01018"
        : "/assets/EQ-A";

  return (
    <div className={`app-shell ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}>
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      <div
        className={`sidebar-backdrop ${navOpen ? "open" : ""}`}
        aria-hidden="true"
        onClick={closeNav}
      />

      <aside className={`sidebar ${navOpen ? "open" : ""}`} aria-label="Workspace navigation">
        <div className="row-between" style={{ paddingRight: 2 }}>
          <Link href="/workspace" onClick={closeNav} className="brand">
            <div className="monogram-brand" style={{ width: 34, height: 34, fontSize: 13 }} aria-hidden="true">
              ₹L
            </div>
            <div>
              <div className="brand-title">RupeeLens</div>
              <div className="brand-sub">Indian Equity Research</div>
            </div>
          </Link>
          <button
            type="button"
            className="btn btn-sm btn-ghost mobile-menu-btn"
            style={{ color: "var(--nav-text)" }}
            onClick={closeNav}
            aria-label="Close navigation menu"
          >
            <IconX size={16} />
          </button>
        </div>

        <Link href="/research" onClick={closeNav} className="new-research-btn">
          <IconPlus size={15} />
          <span>New AI Research</span>
        </Link>

        <nav className="nav-section" aria-label="Primary">
          <div className="nav-label">Workspace</div>
          <Link
            href="/workspace"
            onClick={closeNav}
            className={`nav-link ${pathname === "/workspace" ? "active" : ""}`}
          >
            <IconGrid size={16} />
            <span>Market Overview</span>
          </Link>
          <Link
            href={explorerHref}
            onClick={closeNav}
            className={`nav-link ${pathname.startsWith("/assets") ? "active" : ""}`}
          >
            <IconCompass size={16} />
            <span>Market Explorer</span>
          </Link>
          <Link
            href="/research"
            onClick={closeNav}
            className={`nav-link ${pathname.startsWith("/research") ? "active" : ""}`}
          >
            <IconMessage size={16} />
            <span>AI Research</span>
          </Link>
          <Link
            href="/portfolio"
            onClick={closeNav}
            className={`nav-link ${pathname.startsWith("/portfolio") ? "active" : ""}`}
          >
            <IconBriefcase size={16} />
            <span>Portfolio</span>
          </Link>
          <Link
            href="/history"
            onClick={closeNav}
            className={`nav-link ${pathname.startsWith("/history") ? "active" : ""}`}
          >
            <IconHistory size={16} />
            <span>History</span>
          </Link>
          <Link
            href="/settings"
            onClick={closeNav}
            className={`nav-link ${pathname.startsWith("/settings") ? "active" : ""}`}
          >
            <IconSettings size={16} />
            <span>Settings</span>
          </Link>
        </nav>

        <div className="nav-section">
          <div className="nav-label">Recent Sessions</div>
          {sessionsLoading ? (
            <p style={{ padding: "4px 11px", fontSize: 12, color: "var(--nav-text-muted)" }}>
              Loading sessions…
            </p>
          ) : sessions.length === 0 ? (
            <p style={{ padding: "4px 11px", fontSize: 12, color: "var(--nav-text-muted)" }}>
              No saved sessions yet
            </p>
          ) : (
            sessions.slice(0, 8).map((s) => {
              const href = `/sessions/${encodeURIComponent(s.id)}`;
              const active = pathname === href || pathname.startsWith(`${href}/`);
              return (
                <Link key={s.id} href={href} onClick={closeNav} className={`nav-link ${active ? "active" : ""}`}>
                  <IconMessage size={14} style={{ flexShrink: 0, opacity: 0.72 }} />
                  <span className="nav-session-title" title={`${s.title} · ${formatTimestamp(s.created_at)}`}>
                    {s.title}
                  </span>
                </Link>
              );
            })
          )}
        </div>

        <div className="sidebar-bottom">
          <Link href="/" onClick={closeNav} className="nav-link">
            <IconHome size={15} />
            <span>Landing Story</span>
          </Link>

          <Link href="/settings" onClick={closeNav} className="sidebar-footer-card">
            <strong>
              <span className="status-dot" style={{ background: statusDotColor }} aria-hidden="true" />
              <span>
                {connectionState === "checking"
                  ? "Checking connection…"
                  : connectionState === "unavailable"
                    ? "Backend Unavailable"
                    : connectionState === "auth_required"
                      ? "Authorization Required"
                      : connectionState === "connected_live"
                        ? "Live Research Engine"
                        : connectionState === "connected_fixture"
                          ? "Fixture API Mode"
                          : "Demo · Synthetic"}
              </span>
            </strong>
            <span>
              {connectionState === "checking"
                ? "Checking local backend and data provider status."
                : connectionState === "unavailable"
                  ? "Connection failed. Click to retry or switch to Demo mode."
                  : connectionState === "auth_required"
                    ? "Upstox authorization required. Review connection in Settings."
                    : connectionState === "connected_live"
                      ? "Connected to local storage and market feed. Configure in Settings."
                      : connectionState === "connected_fixture"
                        ? "Connected to local fixture API. Configure in Settings."
                        : "Offline browser fixtures active. Click to connect live data."}
            </span>
          </Link>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              ref={toggleBtnRef}
              type="button"
              className="sidebar-toggle-btn"
              onClick={toggleSidebar}
              aria-expanded={navOpen || !sidebarCollapsed}
              aria-label={navOpen || !sidebarCollapsed ? "Toggle navigation menu" : "Show sidebar"}
              title={sidebarCollapsed ? "Show sidebar" : "Hide sidebar"}
            >
              <IconMenu size={16} />
            </button>
            <span className="topbar-breadcrumb">{routeTitle(pathname)}</span>
          </div>
          <div className="topbar-actions">
            <Link href="/settings" style={{ textDecoration: "none" }}>
              <Badge label={badgeLabel} tone={badgeTone} />
            </Link>
            {!pathname.startsWith("/research") && (
              <Link href="/research" className="btn btn-sm btn-primary">
                <IconPlus size={14} />
                <span>Research</span>
              </Link>
            )}
          </div>
        </header>

        <AnimatePresence>
          {connectionError && (
            <m.div
              key="conn-error"
              initial={{ opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              className="banner banner-negative"
              role="alert"
              style={{ margin: "12px 24px 0", flexDirection: "row", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}
            >
              <span>
                <strong>Backend connection issue:</strong> {connectionError}
              </span>
              <div className="row" style={{ gap: 8 }}>
                <button type="button" className="btn btn-sm" onClick={() => refreshSessions()}>
                  <IconRefresh size={13} />
                  <span>Retry API</span>
                </button>
                <button type="button" className="btn btn-sm" onClick={() => setPreferredMode("demo")}>
                  Switch to Demo
                </button>
              </div>
            </m.div>
          )}
        </AnimatePresence>

        <main id="main-content" className={isChatRoute ? "content-flush" : "content"}>
          {children}
        </main>
      </div>
    </div>
  );
}
