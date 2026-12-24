"use client";

import { useCallback, useEffect, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import { IconRefresh, IconShield } from "@/components/ui/Icons";
import { STAGE_ORDER } from "@/lib/format";
import { useWorkspace } from "@/lib/workspace-context";

type SectionId = "display" | "data" | "upstox" | "methodology" | "safety";

interface UpstoxStatus {
  provider: string;
  mode: string;
  configured: boolean;
  auth_method: string | null;
  status: string;
  expires_at: string | null;
  redirect_uri: string;
  message: string;
  last_error_code: string | null;
  docs_checked_at: string;
}

export default function SettingsPage() {
  const { mode, health, preferredMode, setPreferredMode, resetDemo } = useWorkspace();
  const [section, setSection] = useState<SectionId>("display");
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [density, setDensity] = useState<"comfortable" | "compact">("comfortable");
  const [navLayout, setNavLayout] = useState<"horizontal" | "vertical">("horizontal");
  const [sidebarAutoMinimize, setSidebarAutoMinimize] = useState(true);
  const [note, setNote] = useState<{ text: string; tone: "positive" | "negative" | "info" } | null>(null);
  const [upstox, setUpstox] = useState<UpstoxStatus | null>(null);
  const [upstoxError, setUpstoxError] = useState<string | null>(null);
  const [upstoxBusy, setUpstoxBusy] = useState(false);

  const loadUpstoxStatus = useCallback(async () => {
    if (mode !== "live") {
      setUpstox(null);
      setUpstoxError(null);
      return;
    }
    setUpstoxError(null);
    try {
      const res = await fetch("/api/v1/providers/upstox/status", { cache: "no-store" });
      if (res.ok) {
        setUpstox((await res.json()) as UpstoxStatus);
      } else {
        setUpstoxError(`Unable to fetch Upstox status (HTTP ${res.status}).`);
      }
    } catch {
      setUpstoxError("Backend unreachable while checking Upstox status.");
    }
  }, [mode]);

  useEffect(() => {
    loadUpstoxStatus();
  }, [loadUpstoxStatus]);

  useEffect(() => {
    const savedTheme = window.localStorage.getItem("ira-theme-v3");
    if (savedTheme === "light" || savedTheme === "dark") setTheme(savedTheme);
    else setTheme("light");
    const savedDensity = window.localStorage.getItem("ira-density");
    if (savedDensity === "compact" || savedDensity === "comfortable") setDensity(savedDensity);
    const savedNavLayout = window.localStorage.getItem("ira-nav-layout");
    setNavLayout(savedNavLayout === "vertical" ? "vertical" : "horizontal");
    const savedAutoMinimize = window.localStorage.getItem("ira-sidebar-auto-minimize");
    if (savedAutoMinimize === "0") setSidebarAutoMinimize(false);
  }, []);

  const applyTheme = (next: "light" | "dark") => {
    setTheme(next);
    window.localStorage.setItem("ira-theme-v3", next);
    document.documentElement.setAttribute("data-theme", next);
    setNote({ text: `Appearance updated to ${next === "dark" ? "Obsidian" : "Light"} mode.`, tone: "positive" });
  };

  const applyDensity = (next: "comfortable" | "compact") => {
    setDensity(next);
    window.localStorage.setItem("ira-density", next);
    document.documentElement.setAttribute("data-density", next);
    setNote({ text: `Table density set to ${next}.`, tone: "positive" });
  };

  const applyNavLayout = (next: "horizontal" | "vertical") => {
    setNavLayout(next);
    window.localStorage.setItem("ira-nav-layout", next);
    document.documentElement.setAttribute("data-nav-layout", next);
    window.dispatchEvent(new CustomEvent("ira-nav-layout-change", { detail: next }));
    setNote({
      text: `Navigation layout set to ${next === "horizontal" ? "Horizontal (Top Bar)" : "Vertical (Left Panel)"}.`,
      tone: "positive",
    });
  };

  const applySidebarAutoMinimize = (next: boolean) => {
    setSidebarAutoMinimize(next);
    window.localStorage.setItem("ira-sidebar-auto-minimize", next ? "1" : "0");
    window.dispatchEvent(new CustomEvent("ira-sidebar-auto-minimize-change", { detail: next }));
    setNote({
      text: `Sidebar auto-minimize turned ${next ? "on" : "off"}.`,
      tone: "positive",
    });
  };

  return (
    <div className="content-narrow stack-lg">
      <div className="page-header">
        <div className="page-header-copy">
          <h1>Settings &amp; Methodology</h1>
          <p className="small muted">
            Local-only display preferences, synthetic demo controls, Upstox read-only configuration, and pipeline
            documentation.
          </p>
        </div>
      </div>

      {note && (
        <div className={`banner banner-${note.tone}`} role="status">
          <span>{note.text}</span>
        </div>
      )}

      <div className="settings-split">
        <nav className="settings-nav" aria-label="Settings sections">
          {(
            [
              ["display", "Display"],
              ["data", "Data & Demo Mode"],
              ["upstox", "Upstox (Read-Only)"],
              ["methodology", "Methodology"],
              ["safety", "Safety & Rights"],
            ] as Array<[SectionId, string]>
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              className={`settings-nav-item ${section === id ? "active" : ""}`}
              onClick={() => setSection(id)}
            >
              {label}
            </button>
          ))}
        </nav>

        <div className="stack-lg">
          {section === "display" && (
            <section className="card stack">
              <h2>Display Preferences</h2>
              <fieldset className="field" style={{ border: "none", padding: 0, margin: 0 }}>
                <legend style={{ fontSize: 12, fontWeight: 500, color: "var(--text-secondary)", marginBottom: 6 }}>
                  Appearance theme
                </legend>
                <div className="row">
                  <button
                    type="button"
                    className={`btn btn-sm ${theme === "light" ? "btn-primary" : ""}`}
                    onClick={() => applyTheme("light")}
                  >
                    Light (Default)
                  </button>
                  <button
                    type="button"
                    className={`btn btn-sm ${theme === "dark" ? "btn-primary" : ""}`}
                    onClick={() => applyTheme("dark")}
                  >
                    Obsidian
                  </button>
                </div>
              </fieldset>

              <fieldset className="field" style={{ border: "none", padding: 0, margin: 0 }}>
                <legend style={{ fontSize: 12, fontWeight: 500, color: "var(--text-secondary)", marginBottom: 6 }}>
                  Table density
                </legend>
                <div className="row">
                  <button
                    type="button"
                    className={`btn btn-sm ${density === "comfortable" ? "btn-primary" : ""}`}
                    onClick={() => applyDensity("comfortable")}
                  >
                    Comfortable
                  </button>
                  <button
                    type="button"
                    className={`btn btn-sm ${density === "compact" ? "btn-primary" : ""}`}
                    onClick={() => applyDensity("compact")}
                  >
                    Compact
                  </button>
                </div>
              </fieldset>

              <fieldset className="field" style={{ border: "none", padding: 0, margin: 0 }}>
                <legend style={{ fontSize: 12, fontWeight: 500, color: "var(--text-secondary)", marginBottom: 6 }}>
                  Navigation bar position
                </legend>
                <div className="row">
                  <button
                    type="button"
                    className={`btn btn-sm ${navLayout === "horizontal" ? "btn-primary" : ""}`}
                    onClick={() => applyNavLayout("horizontal")}
                  >
                    Horizontal (Default)
                  </button>
                  <button
                    type="button"
                    className={`btn btn-sm ${navLayout === "vertical" ? "btn-primary" : ""}`}
                    onClick={() => applyNavLayout("vertical")}
                  >
                    Vertical (Left Panel)
                  </button>
                </div>
              </fieldset>

              {navLayout === "vertical" && (
                <fieldset className="field" style={{ border: "none", padding: 0, margin: 0 }}>
                  <legend style={{ fontSize: 12, fontWeight: 500, color: "var(--text-secondary)", marginBottom: 6 }}>
                    Auto-minimize sidebar on cursor leave
                  </legend>
                  <div className="row">
                    <button
                      type="button"
                      className={`btn btn-sm ${sidebarAutoMinimize ? "btn-primary" : ""}`}
                      onClick={() => applySidebarAutoMinimize(true)}
                    >
                      On (Default)
                    </button>
                    <button
                      type="button"
                      className={`btn btn-sm ${!sidebarAutoMinimize ? "btn-primary" : ""}`}
                      onClick={() => applySidebarAutoMinimize(false)}
                    >
                      Off
                    </button>
                  </div>
                </fieldset>
              )}
              <p className="small muted">
                Preferences are stored in local browser storage only. No real portfolio data or API credentials are
                stored client-side.
              </p>
            </section>
          )}

          {section === "data" && (
            <section className="card stack">
              <div className="row-between">
                <h2>Data Source &amp; Demo Mode</h2>
                <Badge
                  label={
                    mode === "demo"
                      ? "Standalone Demo Mode"
                      : health?.persistence === "postgresql"
                        ? `PostgreSQL · ${health.data_provider}`
                        : health
                          ? "Fixture API Connected"
                          : "Backend Unreachable"
                  }
                  tone={
                    mode === "demo"
                      ? "warning"
                      : health?.persistence === "postgresql"
                        ? "positive"
                        : health
                          ? "info"
                          : "negative"
                  }
                />
              </div>
              {health && (
                <div className="stack small" style={{ gap: 4, padding: "10px 12px", borderRadius: "var(--radius-sm)", background: "var(--bg-canvas)", border: "1px solid var(--border)" }}>
                  <div>
                    <strong>Persistence:</strong> <span className="mono">{health.persistence}</span>
                  </div>
                  <div>
                    <strong>DATA_PROVIDER:</strong> <span className="mono">{health.data_provider}</span>
                  </div>
                  <div>
                    <strong>MODEL_PROVIDER:</strong> <span className="mono">{health.model_provider}</span>
                  </div>
                  {health.data_provider === "upstox" && (
                    <div>
                      <strong>UPSTOX_OWNER_CONSENT:</strong> <span className="mono">{health.owner_consent ? "1" : "0"}</span> ·{" "}
                      <strong>Status:</strong> <span className="mono">{health.upstox_status ?? "unknown"}</span>
                    </div>
                  )}
                </div>
              )}
              <p className="small muted">
                Auto-detect connects to the local FastAPI backend and surfaces an explicit banner if unreachable (it
                never silently substitutes fake demo data).
              </p>

              <div className="field">
                <span style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)" }}>
                  Transport selection
                </span>
                <div className="row">
                  <button
                    type="button"
                    className={`btn btn-sm ${preferredMode === "auto" ? "btn-primary" : ""}`}
                    onClick={() => {
                      setPreferredMode("auto");
                      setNote({ text: "Transport set to Auto-detect (connects to /api/v1).", tone: "info" });
                    }}
                  >
                    Auto-detect API
                  </button>
                  <button
                    type="button"
                    className={`btn btn-sm ${preferredMode === "demo" ? "btn-primary" : ""}`}
                    onClick={() => {
                      setPreferredMode("demo");
                      setNote({ text: "Switched to Standalone Demo Mode (synthetic fixtures).", tone: "info" });
                    }}
                  >
                    Force Demo Mode
                  </button>
                </div>
              </div>

              {mode === "demo" && (
                <div style={{ paddingTop: 6, borderTop: "1px solid var(--border)" }}>
                  <button
                    type="button"
                    className="btn btn-sm btn-danger"
                    onClick={() => {
                      resetDemo();
                      setNote({ text: "Synthetic demo state reset to canonical G0 baseline.", tone: "positive" });
                    }}
                  >
                    <IconRefresh size={13} />
                    <span>Reset Synthetic Demo State</span>
                  </button>
                </div>
              )}
            </section>
          )}

          {section === "upstox" && (
            <section className="card stack">
              <div className="row-between">
                <h2>Upstox Market Data (Read-Only)</h2>
                <Badge
                  label={
                    mode !== "live"
                      ? "Demo mode"
                      : upstox?.status === "connected"
                        ? "Connected (Read-Only)"
                        : upstox?.status === "expired_token"
                          ? "Expired"
                          : upstox?.status === "authorization_required"
                            ? "Auth Required"
                            : "Not Configured"
                  }
                  tone={
                    mode !== "live"
                      ? "neutral"
                      : upstox?.status === "connected"
                        ? "positive"
                        : upstox?.status === "expired_token"
                          ? "negative"
                          : "warning"
                  }
                />
              </div>
              {mode !== "live" ? (
                <p className="small muted">
                  Switch to <strong>Auto-detect API</strong> in Data &amp; Demo Mode to inspect the server-side Upstox
                  connection. Secrets and tokens never leave the backend.
                </p>
              ) : upstoxError ? (
                <div className="banner banner-negative" role="alert">
                  <strong>Upstox status unavailable</strong>
                  <span>{upstoxError}</span>
                </div>
              ) : (
                <>
                  <p className="small muted">{upstox?.message ?? "Checking server-side Upstox status…"}</p>
                  <div className="stack small" style={{ gap: 4 }}>
                    <div>
                      <strong>Mode:</strong> Read-only (no order or trading routes)
                    </div>
                    <div>
                      <strong>Auth method:</strong> {upstox?.auth_method ?? "None"}
                    </div>
                    <div>
                      <strong>Callback URL (register in Upstox app):</strong>{" "}
                      <span className="mono">{upstox?.redirect_uri ?? "http://127.0.0.1:8000/api/v1/providers/upstox/callback"}</span>
                    </div>
                    {upstox?.expires_at && (
                      <div>
                        <strong>Token expiry (3:30 AM IST reset):</strong> {upstox.expires_at}
                      </div>
                    )}
                    {upstox?.last_error_code && (
                      <div>
                        <strong>Last error code:</strong> <span className="mono">{upstox.last_error_code}</span>
                      </div>
                    )}
                  </div>
                  <div className="row" style={{ gap: 8 }}>
                    <button
                      type="button"
                      className="btn btn-sm btn-primary"
                      disabled={upstoxBusy || !upstox?.configured}
                      onClick={async () => {
                        setUpstoxBusy(true);
                        try {
                          const res = await fetch("/api/v1/providers/upstox/authorize", { method: "POST" });
                          const data = (await res.json()) as { authorize_url?: string; message?: string };
                          if (res.ok && data.authorize_url) {
                            window.open(data.authorize_url, "_blank", "noopener,noreferrer");
                            setNote({ text: "Opened Upstox login dialog in a new tab. Return here and click Refresh status after approving.", tone: "info" });
                          } else {
                            setNote({ text: data.message ?? `Could not start Upstox authorization (HTTP ${res.status}).`, tone: "negative" });
                          }
                        } catch {
                          setNote({ text: "Network error starting Upstox authorization.", tone: "negative" });
                        } finally {
                          setUpstoxBusy(false);
                        }
                      }}
                    >
                      Authorize Upstox
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={upstoxBusy}
                      onClick={() => loadUpstoxStatus()}
                    >
                      Refresh status
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm btn-danger"
                      disabled={upstoxBusy || upstox?.status !== "connected"}
                      onClick={async () => {
                        setUpstoxBusy(true);
                        try {
                          const res = await fetch("/api/v1/providers/upstox/disconnect", { method: "POST" });
                          await loadUpstoxStatus();
                          if (res.ok) {
                            setNote({ text: "Cleared server-side OAuth token (note: env UPSTOX_ANALYTICS_TOKEN remains active until removed from server .env).", tone: "info" });
                          } else {
                            setNote({ text: `Disconnect failed (HTTP ${res.status}).`, tone: "negative" });
                          }
                        } catch {
                          setNote({ text: "Network error while disconnecting Upstox.", tone: "negative" });
                        } finally {
                          setUpstoxBusy(false);
                        }
                      }}
                    >
                      Disconnect
                    </button>
                  </div>
                  <p className="small muted">
                    Zero secrets or access tokens are sent to or stored in your browser. Docs checked:{" "}
                    {upstox?.docs_checked_at ?? "2026-12-23"}.
                  </p>
                </>
              )}
            </section>
          )}

          {section === "methodology" && (
            <section className="card stack">
              <h2>Research Pipeline Methodology</h2>
              <p className="small muted">
                The authoritative research DAG executes deterministic stages with explicit dispositions and
                point-in-time evidence cutoffs.
              </p>
              <div className="stage-track">
                {STAGE_ORDER.map((s) => (
                  <span key={s} className="stage-pill done">
                    {s}
                  </span>
                ))}
              </div>
              <ul className="small muted" style={{ margin: 0, paddingLeft: 18 }}>
                <li>Hard exclusions (tradability, budget affordability, freshness) are never overridden by soft scores.</li>
                <li>Equities &amp; ETFs display OHLC candlesticks; Mutual Funds &amp; Commodity FoFs display NAV lines only.</li>
                <li>Economic calculations, rankings, and P&amp;L are computed strictly on the backend (Decimal / paise).</li>
              </ul>
            </section>
          )}

          {section === "safety" && (
            <section className="card stack">
              <div className="row" style={{ gap: 8 }}>
                <IconShield size={18} />
                <h2>Safety, Privacy &amp; External Assets</h2>
              </div>
              <ul className="small muted" style={{ margin: 0, paddingLeft: 18 }}>
                <li>Single-owner private local research workspace. Zero brokerage order execution.</li>
                <li>Zero paid API or inference subscriptions required for standalone frontend demo.</li>
                <li>
                  Home Hero 3D scene loads only the owner-supplied Spline viewer script and scene URL; static SVG
                  fallback renders immediately offline or with reduced motion.
                </li>
                <li>No analytics trackers, cookies, or third-party data uploads.</li>
              </ul>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
