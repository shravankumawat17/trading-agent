"use client";

import { AnimatePresence } from "motion/react";
import * as m from "motion/react-m";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { NotificationBell } from "@/components/layout/NotificationBell";
import { OUTVIS_BRAND, OutvisIcon, OutvisWordmark } from "@/components/brand/OutvisLogo";
import { Badge } from "@/components/ui/Badge";
import {
  IconBell,
  IconBriefcase,
  IconChevronDown,
  IconCompass,
  IconGrid,
  IconHistory,
  IconHome,
  IconMenu,
  IconMessage,
  IconPlus,
  IconRefresh,
  IconSearch,
  IconSettings,
  IconSparkles,
  IconX,
} from "@/components/ui/Icons";
import { formatTimestamp } from "@/lib/format";
import { useWorkspace } from "@/lib/workspace-context";

type NavLayout = "horizontal" | "vertical";

function routeTitle(pathname: string): string {
  if (pathname.startsWith("/workspace")) return "Market Overview";
  if (pathname.startsWith("/research")) return "AI Research";
  if (pathname.startsWith("/portfolio")) return "Portfolio Ledger";
  if (pathname.startsWith("/assets")) return "Market Explorer";
  if (pathname.startsWith("/history")) return "Session History";
  if (pathname.startsWith("/notifications")) return "Messages & Alerts";
  if (pathname.startsWith("/settings")) return "Settings";
  if (pathname.includes("/runs/")) return "Research Allocation Report";
  if (pathname.startsWith("/sessions/")) return "AI Research Session";
  return "Workspace";
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [navLayout, setNavLayout] = useState<NavLayout>("horizontal");
  const [navOpen, setNavOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [autoMinimizeSidebar, setAutoMinimizeSidebar] = useState(true);
  const toggleBtnRef = useRef<HTMLButtonElement>(null);
  const moreRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const collapseTimerRef = useRef<number | null>(null);
  const { mode, connectionState, health, sessions, sessionsLoading, connectionError, refreshSessions, setPreferredMode } = useWorkspace();

  const clearCollapseTimer = useCallback(() => {
    if (collapseTimerRef.current !== null) {
      window.clearTimeout(collapseTimerRef.current);
      collapseTimerRef.current = null;
    }
  }, []);

  const setCollapsedState = useCallback((next: boolean) => {
    setSidebarCollapsed(next);
    try {
      window.localStorage.setItem("ira-sidebar-collapsed", next ? "1" : "0");
    } catch {
      // ignore storage errors
    }
  }, []);

  useEffect(() => {
    return () => clearCollapseTimer();
  }, [clearCollapseTimer]);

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
    if (!moreOpen) return;
    const onMouseDown = (e: MouseEvent) => {
      if (moreRef.current && !moreRef.current.contains(e.target as Node)) {
        setMoreOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMoreOpen(false);
    };
    window.addEventListener("mousedown", onMouseDown);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("mousedown", onMouseDown);
      window.removeEventListener("keydown", onKey);
    };
  }, [moreOpen]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      } else if (e.key === "Escape" && searchOpen) {
        setSearchOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [searchOpen]);

  useEffect(() => {
    if (searchOpen) {
      setSearchQuery("");
      window.setTimeout(() => searchInputRef.current?.focus(), 0);
    }
  }, [searchOpen]);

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
    const autoMinimize = window.localStorage.getItem("ira-sidebar-auto-minimize");
    if (autoMinimize === "0") {
      setAutoMinimizeSidebar(false);
    }
    const density = window.localStorage.getItem("ira-density");
    if (density === "compact" || density === "comfortable") {
      document.documentElement.setAttribute("data-density", density);
    }

    const savedLayout = window.localStorage.getItem("ira-nav-layout");
    const initialLayout: NavLayout = savedLayout === "vertical" ? "vertical" : "horizontal";
    setNavLayout(initialLayout);
    document.documentElement.setAttribute("data-nav-layout", initialLayout);

    const onNavLayoutChange = (e: Event) => {
      const next = (e as CustomEvent<NavLayout>).detail === "vertical" ? "vertical" : "horizontal";
      setNavLayout(next);
      document.documentElement.setAttribute("data-nav-layout", next);
    };
    const onAutoMinimizeChange = (e: Event) => {
      const next = (e as CustomEvent<boolean>).detail;
      setAutoMinimizeSidebar(Boolean(next));
      if (!next) {
        clearCollapseTimer();
      }
    };
    const onStorage = (e: StorageEvent) => {
      if (e.key === "ira-sidebar-auto-minimize") {
        const next = e.newValue !== "0";
        setAutoMinimizeSidebar(next);
        if (!next) {
          clearCollapseTimer();
        }
      } else if (e.key === "ira-nav-layout") {
        const next: NavLayout = e.newValue === "vertical" ? "vertical" : "horizontal";
        setNavLayout(next);
        document.documentElement.setAttribute("data-nav-layout", next);
      }
    };
    window.addEventListener("ira-nav-layout-change", onNavLayoutChange);
    window.addEventListener("ira-sidebar-auto-minimize-change", onAutoMinimizeChange);
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener("ira-nav-layout-change", onNavLayoutChange);
      window.removeEventListener("ira-sidebar-auto-minimize-change", onAutoMinimizeChange);
      window.removeEventListener("storage", onStorage);
    };
  }, [clearCollapseTimer]);

  const isUpstox = health?.data_provider === "upstox";
  const explorerHref =
    mode === "demo"
      ? "/assets/EQ-A"
      : isUpstox
        ? "/assets/eq%3ANSE%3AINE002A01018"
        : "/assets/EQ-A";

  const quickNavItems = useMemo(
    () => [
      { label: "AI Research Agent", meta: "Primary Studio", href: "/research" },
      { label: "Market Overview", meta: "Workspace", href: "/workspace" },
      { label: "Market Explorer", meta: "Charts & Quotes", href: explorerHref },
      { label: "Portfolio Ledger", meta: "Holdings & P&L", href: "/portfolio" },
      { label: "Messages & Alerts", meta: "Live Moves & AI News", href: "/notifications" },
      { label: "Session History", meta: "Saved Runs", href: "/history" },
      { label: "Settings & Methodology", meta: "Preferences", href: "/settings" },
      { label: "Landing Story", meta: "Product Overview", href: "/" },
    ],
    [explorerHref],
  );

  if (pathname === "/") {
    return <>{children}</>;
  }

  const toggleSidebar = () => {
    clearCollapseTimer();
    if (typeof window !== "undefined" && window.innerWidth <= 960) {
      setNavOpen((v) => !v);
    } else {
      setCollapsedState(!sidebarCollapsed);
    }
  };

  const handleSidebarMouseEnter = () => {
    clearCollapseTimer();
  };

  const handleSidebarMouseLeave = () => {
    if (typeof window === "undefined" || window.innerWidth <= 960 || sidebarCollapsed || !autoMinimizeSidebar) {
      return;
    }
    clearCollapseTimer();
    collapseTimerRef.current = window.setTimeout(() => {
      collapseTimerRef.current = null;
      setCollapsedState(true);
    }, 150);
  };

  const handleEdgeHover = () => {
    if (typeof window === "undefined" || window.innerWidth <= 960 || !sidebarCollapsed || !autoMinimizeSidebar) {
      return;
    }
    clearCollapseTimer();
    setCollapsedState(false);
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

  const normalizedQuery = searchQuery.trim().toLowerCase();
  const filteredNav = quickNavItems.filter(
    (item) =>
      !normalizedQuery ||
      item.label.toLowerCase().includes(normalizedQuery) ||
      item.meta.toLowerCase().includes(normalizedQuery),
  );
  const filteredSessions = sessions
    .filter((s) => !normalizedQuery || s.title.toLowerCase().includes(normalizedQuery))
    .slice(0, 6);

  const navigateFromSearch = (href: string) => {
    setSearchOpen(false);
    router.push(href);
  };

  const isHorizontal = navLayout === "horizontal";

  const sidebarDrawer = (
    <>
      <div
        className={`sidebar-backdrop ${navOpen ? "open" : ""}`}
        aria-hidden="true"
        onClick={closeNav}
      />

      {!isHorizontal && sidebarCollapsed && autoMinimizeSidebar && (
        <div
          className="sidebar-hover-edge"
          aria-hidden="true"
          onMouseEnter={handleEdgeHover}
        />
      )}

      <aside
        className={`sidebar ${navOpen ? "open" : ""}`}
        aria-label="Workspace navigation"
        onMouseEnter={!isHorizontal ? handleSidebarMouseEnter : undefined}
        onMouseLeave={!isHorizontal ? handleSidebarMouseLeave : undefined}
      >
        <div className="row-between" style={{ paddingRight: 2 }}>
          <Link href="/workspace" onClick={closeNav} className="brand" aria-label={`${OUTVIS_BRAND.name} — ${OUTVIS_BRAND.tagline}`}>
            <div className="monogram-brand" style={{ width: 34, height: 34 }} aria-hidden="true">
              <OutvisIcon size={20} />
            </div>
            <div>
              <div className="brand-title">
                <OutvisWordmark height={18} />
              </div>
              <div className="brand-sub">{OUTVIS_BRAND.tagline}</div>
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
            href="/research"
            onClick={closeNav}
            className={`nav-link ${pathname.startsWith("/research") ? "active" : ""}`}
          >
            <IconSparkles size={16} />
            <span>AI Research</span>
          </Link>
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
            href="/portfolio"
            onClick={closeNav}
            className={`nav-link ${pathname.startsWith("/portfolio") ? "active" : ""}`}
          >
            <IconBriefcase size={16} />
            <span>Portfolio</span>
          </Link>
          <Link
            href="/notifications"
            onClick={closeNav}
            className={`nav-link ${pathname.startsWith("/notifications") ? "active" : ""}`}
          >
            <IconBell size={16} />
            <span>Alerts &amp; News</span>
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
    </>
  );

  const mainShellContent = (
    <>
      <AnimatePresence>
        {connectionError && (
          <m.div
            key="conn-error"
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            className="banner banner-negative"
            role="alert"
            style={{
              margin: "12px 24px 0",
              flexDirection: "row",
              alignItems: "center",
              justifyContent: "space-between",
              flexWrap: "wrap",
              gap: 10,
            }}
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
    </>
  );

  const commandPalette = searchOpen ? (
    <div
      className="cmdk-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Quick navigation search"
      onClick={(e) => {
        if (e.target === e.currentTarget) setSearchOpen(false);
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") setSearchOpen(false);
      }}
    >
      <div className="cmdk-dialog">
        <div className="cmdk-input-row">
          <IconSearch size={16} />
          <input
            ref={searchInputRef}
            type="text"
            className="cmdk-input"
            placeholder="Jump to workspace, research session, or symbol…"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                if (filteredNav.length > 0) {
                  navigateFromSearch(filteredNav[0].href);
                } else if (filteredSessions.length > 0) {
                  navigateFromSearch(`/sessions/${encodeURIComponent(filteredSessions[0].id)}`);
                } else if (searchQuery.trim()) {
                  navigateFromSearch(`/assets/${encodeURIComponent(searchQuery.trim().toUpperCase())}`);
                }
              }
            }}
          />
          <button
            type="button"
            className="btn btn-sm btn-ghost"
            onClick={() => setSearchOpen(false)}
            aria-label="Close search"
          >
            <IconX size={15} />
          </button>
        </div>

        <div className="cmdk-list">
          {filteredNav.length > 0 && (
            <>
              <div className="cmdk-group-label">Navigation</div>
              {filteredNav.map((item) => (
                <button
                  key={item.href}
                  type="button"
                  className="cmdk-item"
                  onClick={() => navigateFromSearch(item.href)}
                >
                  <span className="cmdk-item-left">
                    <span>{item.label}</span>
                  </span>
                  <span className="cmdk-item-meta">{item.meta}</span>
                </button>
              ))}
            </>
          )}

          {filteredSessions.length > 0 && (
            <>
              <div className="cmdk-group-label">Recent Sessions</div>
              {filteredSessions.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  className="cmdk-item"
                  onClick={() => navigateFromSearch(`/sessions/${encodeURIComponent(s.id)}`)}
                >
                  <span className="cmdk-item-left">
                    <IconMessage size={14} style={{ opacity: 0.7 }} />
                    <span className="nav-session-title">{s.title}</span>
                  </span>
                  <span className="cmdk-item-meta">{formatTimestamp(s.created_at)}</span>
                </button>
              ))}
            </>
          )}

          {searchQuery.trim() && (
            <>
              <div className="cmdk-group-label">Market Explorer</div>
              <button
                type="button"
                className="cmdk-item"
                onClick={() =>
                  navigateFromSearch(`/assets/${encodeURIComponent(searchQuery.trim().toUpperCase())}`)
                }
              >
                <span className="cmdk-item-left">
                  <IconCompass size={14} style={{ opacity: 0.7 }} />
                  <span>Open &ldquo;{searchQuery.trim().toUpperCase()}&rdquo; in Market Explorer</span>
                </span>
                <span className="cmdk-item-meta">Symbol</span>
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  ) : null;

  if (isHorizontal) {
    const stripShortcuts =
      mode === "demo"
        ? [
            { label: "EQ-A", tag: "Equity", href: "/assets/EQ-A" },
            { label: "EQ-D", tag: "Equity", href: "/assets/EQ-D" },
            { label: "ETF-A", tag: "ETF", href: "/assets/ETF-A" },
            { label: "MF-A", tag: "Mutual Fund", href: "/assets/MF-A" },
            { label: "GOLD-A", tag: "Commodity", href: "/assets/GOLD-A" },
          ]
        : isUpstox
          ? [
              { label: "RELIANCE", tag: "NSE EQ", href: "/assets/eq%3ANSE%3AINE002A01018" },
              { label: "HDFCBANK", tag: "NSE EQ", href: "/assets/eq%3ANSE%3AINE040A01034" },
              { label: "TCS", tag: "NSE EQ", href: "/assets/eq%3ANSE%3AINE467B01029" },
              { label: "INFY", tag: "NSE EQ", href: "/assets/eq%3ANSE%3AINE009A01021" },
            ]
          : [
              { label: "EQ-A", tag: "Equity", href: "/assets/EQ-A" },
              { label: "ETF-A", tag: "ETF", href: "/assets/ETF-A" },
              { label: "GOLD-A", tag: "Commodity", href: "/assets/GOLD-A" },
            ];

    return (
      <div className="app-shell-horizontal">
        <a href="#main-content" className="skip-link">
          Skip to main content
        </a>

        <nav className="market-strip" aria-label="Workspace quick bar">
          <div className="market-strip-inner">
            <div className="market-strip-items">
              {stripShortcuts.map((item) => (
                <Link key={item.label} href={item.href} className="market-strip-item">
                  <strong>{item.label}</strong>
                  <span className="market-strip-pill">{item.tag}</span>
                </Link>
              ))}
            </div>
            <div className="market-strip-items" style={{ gap: 12 }}>
              <span className="muted">
                {connectionState === "connected_live"
                  ? isUpstox
                    ? "Upstox Read-Only Feed"
                    : "Local Research Engine"
                  : connectionState === "connected_fixture"
                    ? "Synthetic Fixture API"
                    : connectionState === "auth_required"
                      ? "Upstox Auth Required"
                      : "Demo · Synthetic"}
              </span>
              <span className="muted">·</span>
              <span className="muted">No Brokerage Orders</span>
            </div>
          </div>
        </nav>

        <header className="topnav">
          <div className="topnav-inner">
            <div className="topnav-left">
              <button
                ref={toggleBtnRef}
                type="button"
                className="sidebar-toggle-btn topnav-mobile-btn"
                onClick={() => setNavOpen((v) => !v)}
                aria-expanded={navOpen}
                aria-label="Toggle navigation menu"
              >
                <IconMenu size={16} />
              </button>

              <Link href="/workspace" className="topnav-brand" aria-label={`${OUTVIS_BRAND.name} — ${OUTVIS_BRAND.tagline}`}>
                <div className="monogram-brand" style={{ width: 30, height: 30 }} aria-hidden="true">
                  <OutvisIcon size={17} />
                </div>
                <div className="topnav-brand-lockup">
                  <OutvisWordmark height={18} className="topnav-brand-wordmark" />
                  <span className="topnav-brand-tagline">{OUTVIS_BRAND.tagline}</span>
                </div>
              </Link>

              <button
                type="button"
                className="topnav-search-pill"
                onClick={() => setSearchOpen(true)}
                aria-label="Search workspace and symbols (Ctrl+K)"
              >
                <IconSearch size={14} />
                <span>Search</span>
                <span className="topnav-search-kbd">(Ctrl+K)</span>
              </button>

              <nav className="topnav-links" aria-label="Primary">
                <Link
                  href="/research"
                  className={`topnav-link ${pathname.startsWith("/research") ? "active" : ""}`}
                  style={{ display: "inline-flex", alignItems: "center", gap: 6 }}
                >
                  <IconSparkles size={14} />
                  <span>AI Research</span>
                </Link>
                <Link
                  href="/workspace"
                  className={`topnav-link ${pathname === "/workspace" ? "active" : ""}`}
                >
                  Overview
                </Link>
                <Link
                  href={explorerHref}
                  className={`topnav-link ${pathname.startsWith("/assets") ? "active" : ""}`}
                >
                  Explorer
                </Link>
                <Link
                  href="/portfolio"
                  className={`topnav-link ${pathname.startsWith("/portfolio") ? "active" : ""}`}
                >
                  Portfolio
                </Link>

                <div className="topnav-dropdown-wrap" ref={moreRef}>
                  <button
                    type="button"
                    className={`topnav-link ${
                      moreOpen || pathname.startsWith("/history") || pathname.startsWith("/settings")
                        ? "active"
                        : ""
                    }`}
                    aria-expanded={moreOpen}
                    aria-haspopup="menu"
                    onClick={() => setMoreOpen((v) => !v)}
                  >
                    <span>More</span>
                    <IconChevronDown size={14} />
                  </button>

                  {moreOpen && (
                    <div className="topnav-dropdown" role="menu">
                      <Link
                        href="/notifications"
                        role="menuitem"
                        className={`topnav-dropdown-item ${pathname.startsWith("/notifications") ? "active" : ""}`}
                        onClick={() => setMoreOpen(false)}
                      >
                        <div className="topnav-dropdown-icon">
                          <IconBell size={15} />
                        </div>
                        <div>
                          <div className="topnav-dropdown-title">Messages &amp; Alerts</div>
                          <div className="topnav-dropdown-desc">Live stock moves, AI briefs &amp; news</div>
                        </div>
                      </Link>

                      <Link
                        href="/history"
                        role="menuitem"
                        className={`topnav-dropdown-item ${pathname.startsWith("/history") ? "active" : ""}`}
                        onClick={() => setMoreOpen(false)}
                      >
                        <div className="topnav-dropdown-icon">
                          <IconHistory size={15} />
                        </div>
                        <div>
                          <div className="topnav-dropdown-title">Session History</div>
                          <div className="topnav-dropdown-desc">Review saved runs and allocation reports</div>
                        </div>
                      </Link>

                      <Link
                        href="/settings"
                        role="menuitem"
                        className={`topnav-dropdown-item ${pathname.startsWith("/settings") ? "active" : ""}`}
                        onClick={() => setMoreOpen(false)}
                      >
                        <div className="topnav-dropdown-icon">
                          <IconSettings size={15} />
                        </div>
                        <div>
                          <div className="topnav-dropdown-title">Settings &amp; Layout</div>
                          <div className="topnav-dropdown-desc">Navbar orientation, theme, and Upstox config</div>
                        </div>
                      </Link>

                      <Link
                        href="/"
                        role="menuitem"
                        className="topnav-dropdown-item"
                        onClick={() => setMoreOpen(false)}
                      >
                        <div className="topnav-dropdown-icon">
                          <IconHome size={15} />
                        </div>
                        <div>
                          <div className="topnav-dropdown-title">Landing Story</div>
                          <div className="topnav-dropdown-desc">Product overview and architecture</div>
                        </div>
                      </Link>

                      <div className="topnav-dropdown-divider" />
                      <div className="topnav-dropdown-section">Recent Sessions</div>

                      {sessionsLoading ? (
                        <div className="small muted" style={{ padding: "6px 10px" }}>
                          Loading sessions…
                        </div>
                      ) : sessions.length === 0 ? (
                        <div className="small muted" style={{ padding: "6px 10px" }}>
                          No saved sessions yet
                        </div>
                      ) : (
                        sessions.slice(0, 5).map((s) => {
                          const href = `/sessions/${encodeURIComponent(s.id)}`;
                          const active = pathname === href || pathname.startsWith(`${href}/`);
                          return (
                            <Link
                              key={s.id}
                              href={href}
                              role="menuitem"
                              className={`topnav-dropdown-item ${active ? "active" : ""}`}
                              onClick={() => setMoreOpen(false)}
                            >
                              <div className="topnav-dropdown-icon">
                                <IconMessage size={14} />
                              </div>
                              <div style={{ minWidth: 0 }}>
                                <div className="topnav-dropdown-title nav-session-title">{s.title}</div>
                                <div className="topnav-dropdown-desc">{formatTimestamp(s.created_at)}</div>
                              </div>
                            </Link>
                          );
                        })
                      )}
                    </div>
                  )}
                </div>
              </nav>
            </div>

            <div className="topnav-right">
              <Link href="/settings" style={{ textDecoration: "none" }} className="topnav-desktop-only">
                <Badge label={badgeLabel} tone={badgeTone} />
              </Link>

              <NotificationBell />

              <Link
                href="/settings"
                className={`topnav-icon-btn ${pathname.startsWith("/settings") ? "active" : ""}`}
                aria-label="Settings"
                title="Settings"
              >
                <IconSettings size={17} />
              </Link>

              {!pathname.startsWith("/research") && (
                <Link href="/research" className="btn btn-sm btn-primary topnav-desktop-only">
                  <IconPlus size={14} />
                  <span>Research</span>
                </Link>
              )}
            </div>
          </div>
        </header>

        {sidebarDrawer}
        {mainShellContent}
        {commandPalette}
      </div>
    );
  }

  return (
    <div className={`app-shell ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}>
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      {sidebarDrawer}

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
            <NotificationBell />
            {!pathname.startsWith("/research") && (
              <Link href="/research" className="btn btn-sm btn-primary">
                <IconPlus size={14} />
                <span>Research</span>
              </Link>
            )}
          </div>
        </header>

        {mainShellContent}
      </div>
      {commandPalette}
    </div>
  );
}
