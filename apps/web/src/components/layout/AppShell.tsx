"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import type { Session } from "@/api/client-wrapper/types";
import { Badge } from "@/components/ui/Badge";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [navOpen, setNavOpen] = useState(false);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [backendStatus, setBackendStatus] = useState<"checking" | "ok" | "offline">("checking");

  const loadSessions = useCallback(async () => {
    try {
      const client = createApiClient();
      const res = await client.GET("/api/v1/sessions");
      if (res.data) {
        setSessions(res.data.items);
        setBackendStatus("ok");
      } else {
        setBackendStatus("offline");
      }
    } catch {
      setBackendStatus("offline");
    }
  }, []);

  useEffect(() => {
    loadSessions();
    const theme = window.localStorage.getItem("ira-theme");
    if (theme === "light" || theme === "dark") {
      document.documentElement.setAttribute("data-theme", theme);
    }
    const density = window.localStorage.getItem("ira-density");
    if (density === "compact" || density === "comfortable") {
      document.documentElement.setAttribute("data-density", density);
    }
  }, [loadSessions]);

  const closeNav = () => setNavOpen(false);

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      <aside className={`sidebar ${navOpen ? "open" : ""}`} aria-label="Workspace navigation">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            IR
          </div>
          <div>
            <div className="brand-title">Investment Research</div>
            <div className="brand-sub">Private INR workspace</div>
          </div>
        </div>

        <nav className="nav-section" aria-label="Primary">
          <div className="nav-label">Workspace</div>
          <Link href="/" onClick={closeNav} className={`nav-link ${pathname === "/" ? "active" : ""}`}>
            <span>New Research</span>
          </Link>
          <Link
            href="/portfolio"
            onClick={closeNav}
            className={`nav-link ${pathname.startsWith("/portfolio") ? "active" : ""}`}
          >
            <span>Portfolio</span>
          </Link>
          <Link
            href="/assets/EQ-A"
            onClick={closeNav}
            className={`nav-link ${pathname.startsWith("/assets") ? "active" : ""}`}
          >
            <span>Asset Explorer</span>
          </Link>
          <Link
            href="/history"
            onClick={closeNav}
            className={`nav-link ${pathname.startsWith("/history") ? "active" : ""}`}
          >
            <span>History</span>
          </Link>
          <Link
            href="/settings"
            onClick={closeNav}
            className={`nav-link ${pathname.startsWith("/settings") ? "active" : ""}`}
          >
            <span>Settings</span>
          </Link>
        </nav>

        <div className="nav-section">
          <div className="nav-label">Saved Sessions</div>
          {sessions.length === 0 ? (
            <p className="muted small" style={{ padding: "4px 10px" }}>
              {backendStatus === "offline" ? "Backend unreachable" : "No saved sessions yet"}
            </p>
          ) : (
            sessions.slice(0, 12).map((s) => {
              const href = `/sessions/${encodeURIComponent(s.id)}`;
              const active = pathname === href || pathname.startsWith(`${href}/`);
              return (
                <Link key={s.id} href={href} onClick={closeNav} className={`nav-link ${active ? "active" : ""}`}>
                  <span className="nav-session-title">{s.title}</span>
                </Link>
              );
            })
          )}
        </div>

        <div className="sidebar-footer">
          <strong>Development Fixture Mode</strong>
          <div>All prices, reports, and valuations are synthetic. No live market data or order execution.</div>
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
              {navOpen ? "Close" : "Menu"}
            </button>
            <span className="small muted">Contract v1.0.0 · Loopback</span>
          </div>
          <div className="row">
            <Badge
              label={
                backendStatus === "ok"
                  ? "Fixture API connected"
                  : backendStatus === "offline"
                    ? "Backend offline"
                    : "Connecting..."
              }
              tone={backendStatus === "ok" ? "warning" : backendStatus === "offline" ? "negative" : "neutral"}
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
