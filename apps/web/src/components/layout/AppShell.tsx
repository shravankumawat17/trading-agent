"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import {
  IconBriefcase,
  IconChart,
  IconCompass,
  IconHistory,
  IconMenu,
  IconMessage,
  IconPlus,
  IconSettings,
  IconX,
} from "@/components/ui/Icons";
import { useWorkspace } from "@/lib/workspace-context";

function routeTitle(pathname: string): string {
  if (pathname === "/") return "New Research";
  if (pathname.startsWith("/portfolio")) return "Portfolio";
  if (pathname.startsWith("/assets")) return "Asset Explorer";
  if (pathname.startsWith("/history")) return "Session History";
  if (pathname.startsWith("/settings")) return "Settings & Methodology";
  if (pathname.includes("/runs/")) return "Research Run Report";
  if (pathname.startsWith("/sessions/")) return "Research Session";
  return "Workspace";
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [navOpen, setNavOpen] = useState(false);
  const { mode, health, sessions } = useWorkspace();
  const isPg = mode === "live" && health?.persistence === "postgresql";
  const badgeLabel = isPg
    ? "Integrated · PostgreSQL + Worker (Synthetic)"
    : mode === "live"
      ? "Fixture API · Synthetic"
      : "Demo · Synthetic Data";

  useEffect(() => {
    const theme = window.localStorage.getItem("ira-theme");
    if (theme === "light" || theme === "dark") {
      document.documentElement.setAttribute("data-theme", theme);
    }
    const density = window.localStorage.getItem("ira-density");
    if (density === "compact" || density === "comfortable") {
      document.documentElement.setAttribute("data-density", density);
    }
  }, []);

  const closeNav = () => setNavOpen(false);

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      <div
        className={`sidebar-backdrop ${navOpen ? "open" : ""}`}
        aria-hidden="true"
        onClick={closeNav}
      />

      <aside className={`sidebar ${navOpen ? "open" : ""}`} aria-label="Workspace navigation">
        <div className="row-between" style={{ paddingRight: 4 }}>
          <Link href="/" onClick={closeNav} className="brand">
            <div className="brand-mark" aria-hidden="true">
              RL
            </div>
            <div>
              <div className="brand-title">RupeeLens</div>
              <div className="brand-sub">Indian Research Agent</div>
            </div>
          </Link>
          <button
            type="button"
            className="btn btn-sm btn-ghost mobile-menu-btn"
            onClick={closeNav}
            aria-label="Close navigation menu"
          >
            <IconX size={16} />
          </button>
        </div>

        <Link href="/" onClick={closeNav} className="new-research-btn">
          <IconPlus size={15} />
          <span>New Research</span>
        </Link>

        <nav className="nav-section" aria-label="Primary">
          <div className="nav-label">Workspace</div>
          <Link
            href="/assets/EQ-A"
            onClick={closeNav}
            className={`nav-link ${pathname.startsWith("/assets") ? "active" : ""}`}
          >
            <IconCompass size={16} />
            <span>Asset Explorer</span>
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
            href="/sessions/00000000-0000-0000-0000-000000000001/runs/00000000-0000-0000-0000-000000000002"
            onClick={closeNav}
            className={`nav-link ${pathname.includes("/runs/") ? "active" : ""}`}
          >
            <IconChart size={16} />
            <span>Golden Report</span>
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
          {sessions.length === 0 ? (
            <p className="muted small" style={{ padding: "4px 10px" }}>
              No saved sessions yet
            </p>
          ) : (
            sessions.slice(0, 10).map((s) => {
              const href = `/sessions/${encodeURIComponent(s.id)}`;
              const active = pathname === href || pathname.startsWith(`${href}/`);
              return (
                <Link key={s.id} href={href} onClick={closeNav} className={`nav-link ${active ? "active" : ""}`}>
                  <IconMessage size={14} style={{ flexShrink: 0, opacity: 0.7 }} />
                  <span className="nav-session-title">{s.title}</span>
                </Link>
              );
            })
          )}
        </div>

        <div className="sidebar-footer">
          <strong>{isPg ? "Integrated Engine Mode" : mode === "live" ? "Fixture API Mode" : "Demo / Synthetic Data"}</strong>
          <span>
            {isPg
              ? `PostgreSQL + separate worker active. Provider: ${health?.model_provider ?? "fake"} · Inputs synthetic.`
              : mode === "live"
                ? "Connected to loopback fixture API. Synthetic fixtures only."
                : "Backend disconnected. Using deterministic G0 browser fixtures. No live quotes or orders."}
          </span>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="btn btn-sm mobile-menu-btn"
              onClick={() => setNavOpen((v) => !v)}
              aria-expanded={navOpen}
              aria-label="Toggle navigation menu"
            >
              {navOpen ? <IconX size={16} /> : <IconMenu size={16} />}
            </button>
            <span className="topbar-breadcrumb">{routeTitle(pathname)}</span>
          </div>
          <div className="row">
            <Badge
              label={badgeLabel}
              tone={isPg ? "positive" : mode === "live" ? "info" : "warning"}
            />
          </div>
        </header>

        <main id="main-content" className="content">
          {children}
        </main>
      </div>
    </div>
  );
}
