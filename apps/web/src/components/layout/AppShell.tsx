"use client";

import { AnimatePresence } from "motion/react";
import * as m from "motion/react-m";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { MarketTickerBar } from "@/components/layout/MarketTickerBar";
import { NotificationBell } from "@/components/layout/NotificationBell";
import { OUTVIS_BRAND, OutvisWordmark } from "@/components/brand/OutvisLogo";
import {
  IconBell,
  IconBrain,
  IconBriefcase,
  IconChart,
  IconChevronDown,
  IconCompass,
  IconFileText,
  IconGrid,
  IconHistory,
  IconHome,
  IconLayers,
  IconMenu,
  IconMessage,
  IconPlus,
  IconRefresh,
  IconSearch,
  IconSettings,
  IconSliders,
  IconSparkles,
  IconTrendingUp,
  IconX,
} from "@/components/ui/Icons";
import { DEMO_INSTRUMENTS } from "@/lib/demo-fixtures";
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
  const [openMenu, setOpenMenu] = useState<string | null>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [instrumentMatches, setInstrumentMatches] = useState<
    Array<{ instrument_id: string; name: string; symbol?: string; exchange?: string; asset_type?: string }>
  >([]);
  const [instrumentSearching, setInstrumentSearching] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [autoMinimizeSidebar, setAutoMinimizeSidebar] = useState(true);
  const toggleBtnRef = useRef<HTMLButtonElement>(null);
  const navMenuRef = useRef<HTMLDivElement>(null);
  const menuHoverTimerRef = useRef<number | null>(null);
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
    if (!openMenu) return;
    const onMouseDown = (e: MouseEvent) => {
      if (navMenuRef.current && !navMenuRef.current.contains(e.target as Node)) {
        setOpenMenu(null);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpenMenu(null);
    };
    window.addEventListener("mousedown", onMouseDown);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("mousedown", onMouseDown);
      window.removeEventListener("keydown", onKey);
    };
  }, [openMenu]);

  const handleMenuEnter = useCallback((key: string) => {
    if (menuHoverTimerRef.current !== null) {
      window.clearTimeout(menuHoverTimerRef.current);
      menuHoverTimerRef.current = null;
    }
    setOpenMenu(key);
  }, []);

  const handleMenuLeave = useCallback(() => {
    if (menuHoverTimerRef.current !== null) {
      window.clearTimeout(menuHoverTimerRef.current);
    }
    menuHoverTimerRef.current = window.setTimeout(() => {
      menuHoverTimerRef.current = null;
      setOpenMenu(null);
    }, 130);
  }, []);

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
      setInstrumentMatches([]);
      window.setTimeout(() => searchInputRef.current?.focus(), 0);
    }
  }, [searchOpen]);

  useEffect(() => {
    if (!searchOpen) return;
    const q = searchQuery.trim();
    if (q.length < 2) {
      setInstrumentMatches([]);
      setInstrumentSearching(false);
      return;
    }
    if (mode === "demo") {
      const ql = q.toLowerCase();
      setInstrumentMatches(
        DEMO_INSTRUMENTS.filter(
          (i) => i.instrument_id.toLowerCase().includes(ql) || i.name.toLowerCase().includes(ql),
        )
          .slice(0, 6)
          .map((i) => ({
            instrument_id: i.instrument_id,
            name: i.name,
            exchange: "NSE",
            asset_type: i.asset_type,
          })),
      );
      setInstrumentSearching(false);
      return;
    }
    const controller = new AbortController();
    setInstrumentSearching(true);
    const timer = window.setTimeout(async () => {
      try {
        const params = new URLSearchParams({
          paginate: "1",
          page: "1",
          page_size: "6",
          with_quotes: "0",
          q,
        });
        const res = await fetch(`/api/v1/instruments?${params.toString()}`, {
          cache: "no-store",
          signal: controller.signal,
        });
        if (res.ok) {
          const data = (await res.json()) as {
            items?: Array<{
              instrument_id: string;
              name: string;
              symbol?: string;
              exchange?: string;
              asset_type?: string;
            }>;
          };
          setInstrumentMatches(data.items ?? []);
        }
      } catch {
        // Ignore aborted or transient fetch errors during typing
      } finally {
        setInstrumentSearching(false);
      }
    }, 180);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [mode, searchOpen, searchQuery]);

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
  const isChatRoute =
    pathname.startsWith("/research") ||
    (pathname.startsWith("/sessions/") && !pathname.includes("/runs/"));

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
          <Link href="/workspace" onClick={closeNav} className="brand" aria-label={OUTVIS_BRAND.name}>
            <OutvisWordmark height={22} className="topnav-brand-wordmark" />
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
                if (instrumentMatches.length > 0) {
                  navigateFromSearch(`/assets/${encodeURIComponent(instrumentMatches[0].instrument_id)}`);
                } else if (filteredNav.length > 0) {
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
              <div className="cmdk-group-label">
                Stocks &amp; ETFs {instrumentSearching ? "· Searching…" : ""}
              </div>
              {instrumentMatches.map((item) => (
                <button
                  key={item.instrument_id}
                  type="button"
                  className="cmdk-item"
                  onClick={() => navigateFromSearch(`/assets/${encodeURIComponent(item.instrument_id)}`)}
                >
                  <span className="cmdk-item-left">
                    <IconTrendingUp size={14} style={{ opacity: 0.75, flexShrink: 0 }} />
                    <span className="nav-session-title">
                      {item.symbol ? `${item.symbol} · ${item.name}` : item.name}
                    </span>
                  </span>
                  <span className="cmdk-item-meta">{item.exchange ?? item.asset_type ?? "NSE"}</span>
                </button>
              ))}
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

        <div className="cmdk-footer">
          <span>Type to filter stocks, workspaces, or sessions</span>
          <span>↵ Open · Esc Close</span>
        </div>
      </div>
    </div>
  ) : null;

  if (isHorizontal) {
    const hoverMenus = [
      {
        key: "research",
        label: "AI Research",
        href: "/research",
        active: pathname.startsWith("/research") || pathname.startsWith("/sessions/"),
        icon: <IconSparkles size={14} />,
        items: [
          {
            title: "AI Research Studio",
            desc: "Full-screen Gemini-style chat, thinking trace & PDF upload",
            href: "/research",
            icon: <IconBrain size={15} />,
          },
          {
            title: "Deep Multi-Stock Scan",
            desc: "Screen NSE/BSE stocks & compute INR whole-share allocation",
            href: "/research?mode=scan",
            icon: <IconSliders size={15} />,
          },
          {
            title: "Session History",
            desc: "Resume previous chats, background runs & reports",
            href: "/history",
            icon: <IconHistory size={15} />,
          },
        ],
      },
      {
        key: "overview",
        label: "Overview",
        href: "/workspace",
        active: pathname === "/workspace",
        icon: null,
        items: [
          {
            title: "Market Pulse",
            desc: "Live NSE/BSE movers, gainers, losers & market breadth",
            href: "/workspace",
            icon: <IconTrendingUp size={15} />,
          },
          {
            title: "Cash Equities",
            desc: "Filter Indian stocks by exchange & affordability",
            href: "/workspace?tab=equity",
            icon: <IconGrid size={15} />,
          },
          {
            title: "ETFs & Mutual Funds",
            desc: "Index ETFs, Gold ETFs & AMFI direct plan NAVs",
            href: "/workspace?tab=etf",
            icon: <IconLayers size={15} />,
          },
          {
            title: "Alerts & Market News",
            desc: "Price moves, AI research briefs & feed updates",
            href: "/notifications",
            icon: <IconBell size={15} />,
          },
        ],
      },
      {
        key: "explorer",
        label: "Explorer",
        href: explorerHref,
        active: pathname.startsWith("/assets"),
        icon: null,
        items: [
          {
            title: "Interactive Price Charts",
            desc: "Candlesticks, volume & historical performance",
            href: explorerHref,
            icon: <IconChart size={15} />,
          },
          {
            title: "Gold & Commodity ETFs",
            desc: "Track commodity ETFs and spot benchmarks",
            href: mode === "demo" ? "/assets/GOLD-A" : explorerHref,
            icon: <IconCompass size={15} />,
          },
          {
            title: "Evidence & Fundamentals",
            desc: "Inspect citations, freshness & eligibility status",
            href: explorerHref,
            icon: <IconFileText size={15} />,
          },
        ],
      },
      {
        key: "portfolio",
        label: "Portfolio",
        href: "/portfolio",
        active: pathname.startsWith("/portfolio"),
        icon: null,
        items: [
          {
            title: "Holdings & P&L Ledger",
            desc: "Track realized & unrealized INR performance",
            href: "/portfolio",
            icon: <IconBriefcase size={15} />,
          },
          {
            title: "Record External Fill",
            desc: "Log actual broker executions, price & fees",
            href: "/portfolio#record-fill",
            icon: <IconPlus size={15} />,
          },
        ],
      },
    ];

    return (
      <div className="app-shell-horizontal">
        <a href="#main-content" className="skip-link">
          Skip to main content
        </a>

        <header className="topnav">
          <div className="topnav-inner" ref={navMenuRef}>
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

              <Link href="/workspace" className="topnav-brand" aria-label={OUTVIS_BRAND.name}>
                <OutvisWordmark height={22} className="topnav-brand-wordmark" />
              </Link>

              <nav className="topnav-links" aria-label="Primary">
                {hoverMenus.map((menu) => {
                  const isOpen = openMenu === menu.key;
                  return (
                    <div
                      key={menu.key}
                      role="none"
                      className="topnav-dropdown-wrap"
                      onMouseEnter={() => handleMenuEnter(menu.key)}
                      onMouseLeave={handleMenuLeave}
                    >
                      <Link
                        href={menu.href}
                        className={`topnav-link ${menu.active ? "active" : ""}`}
                        onClick={() => setOpenMenu(null)}
                      >
                        {menu.icon}
                        <span>{menu.label}</span>
                        <IconChevronDown size={12} style={{ opacity: 0.65 }} />
                      </Link>

                      {isOpen && (
                        <div
                          className="topnav-dropdown topnav-mega-menu"
                          role="menu"
                          onMouseEnter={() => handleMenuEnter(menu.key)}
                          onMouseLeave={handleMenuLeave}
                        >
                          <div className="topnav-dropdown-section">{menu.label}</div>
                          {menu.items.map((item) => (
                            <Link
                              key={item.title}
                              href={item.href}
                              role="menuitem"
                              className="topnav-dropdown-item"
                              onClick={() => setOpenMenu(null)}
                            >
                              <div className="topnav-dropdown-icon">{item.icon}</div>
                              <div>
                                <div className="topnav-dropdown-title">{item.title}</div>
                                <div className="topnav-dropdown-desc">{item.desc}</div>
                              </div>
                            </Link>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}

                <div
                  role="none"
                  className="topnav-dropdown-wrap"
                  onMouseEnter={() => handleMenuEnter("more")}
                  onMouseLeave={handleMenuLeave}
                >
                  <button
                    type="button"
                    className={`topnav-link ${
                      openMenu === "more" || pathname.startsWith("/history") || pathname.startsWith("/settings")
                        ? "active"
                        : ""
                    }`}
                    aria-expanded={openMenu === "more"}
                    aria-haspopup="menu"
                    onClick={() => setOpenMenu((v) => (v === "more" ? null : "more"))}
                  >
                    <span>More</span>
                    <IconChevronDown size={12} />
                  </button>

                  {openMenu === "more" && (
                    <div
                      className="topnav-dropdown"
                      role="menu"
                      onMouseEnter={() => handleMenuEnter("more")}
                      onMouseLeave={handleMenuLeave}
                    >
                      <Link
                        href="/notifications"
                        role="menuitem"
                        className={`topnav-dropdown-item ${pathname.startsWith("/notifications") ? "active" : ""}`}
                        onClick={() => setOpenMenu(null)}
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
                        onClick={() => setOpenMenu(null)}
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
                        onClick={() => setOpenMenu(null)}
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
                        onClick={() => setOpenMenu(null)}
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
                              onClick={() => setOpenMenu(null)}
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
              <button
                type="button"
                className="topnav-search-pill"
                onClick={() => setSearchOpen(true)}
                aria-label="Search stocks, ETFs, or sessions (Ctrl+K)"
              >
                <IconSearch size={14} className="topnav-search-icon" />
                <span className="topnav-search-label">Search stocks, sessions…</span>
                <kbd className="topnav-search-kbd">Ctrl K</kbd>
              </button>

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
                  <span>New Research</span>
                </Link>
              )}
            </div>
          </div>
        </header>

        <MarketTickerBar />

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
