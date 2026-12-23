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
  const { mode, preferredMode, setPreferredMode, resetDemo } = useWorkspace();
  const [section, setSection] = useState<SectionId>("display");
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [density, setDensity] = useState<"comfortable" | "compact">("comfortable");
  const [note, setNote] = useState<string | null>(null);
  const [upstox, setUpstox] = useState<UpstoxStatus | null>(null);
  const [upstoxBusy, setUpstoxBusy] = useState(false);

  const loadUpstoxStatus = useCallback(async () => {
    if (mode !== "live") {
      setUpstox(null);
      return;
    }
    try {
      const res = await fetch("/api/v1/providers/upstox/status", { cache: "no-store" });
      if (res.ok) setUpstox((await res.json()) as UpstoxStatus);
    } catch {
      // Backend unreachable
    }
  }, [mode]);

  useEffect(() => {
    loadUpstoxStatus();
  }, [loadUpstoxStatus]);

  useEffect(() => {
    const savedTheme = window.localStorage.getItem("ira-theme");
    if (savedTheme === "dark") setTheme("dark");
    const savedDensity = window.localStorage.getItem("ira-density");
    if (savedDensity === "compact") setDensity("compact");
  }, []);

  const applyTheme = (next: "light" | "dark") => {
    setTheme(next);
    window.localStorage.setItem("ira-theme", next);
    document.documentElement.setAttribute("data-theme", next);
    setNote(`Appearance updated to ${next} mode.`);
  };

  const applyDensity = (next: "comfortable" | "compact") => {
    setDensity(next);
    window.localStorage.setItem("ira-density", next);
    document.documentElement.setAttribute("data-density", next);
    setNote(`Table density set to ${next}.`);
  };

  return (
    <div className="content-narrow stack-lg">
      <div>
        <h1>Settings &amp; Methodology</h1>
        <p className="small muted">
          Local-only display preferences, synthetic demo controls, and research pipeline documentation.
        </p>
      </div>

      {note && (
        <div className="banner banner-positive" role="status">
          <span>{note}</span>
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
              <div className="field">
                <label htmlFor="pref-theme">Appearance theme</label>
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
                    Dark
                  </button>
                </div>
              </div>

              <div className="field">
                <label htmlFor="pref-density">Table density</label>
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
              </div>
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
                  label={mode === "live" ? "Fixture API Connected" : "Standalone Demo Mode"}
                  tone={mode === "live" ? "info" : "warning"}
                />
              </div>
              <p className="small muted">
                When the local FastAPI backend is stopped, the app automatically operates in deterministic,
                explicitly labelled synthetic demo mode using canonical G0 fixtures.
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
                      setNote("Transport set to Auto-detect (uses /api/v1 if reachable, otherwise Demo mode).");
                    }}
                  >
                    Auto-detect API
                  </button>
                  <button
                    type="button"
                    className={`btn btn-sm ${preferredMode === "demo" ? "btn-primary" : ""}`}
                    onClick={() => {
                      setPreferredMode("demo");
                      setNote("Forced Standalone Demo Mode.");
                    }}
                  >
                    Force Demo Mode
                  </button>
                </div>
              </div>

              <div style={{ paddingTop: 6, borderTop: "1px solid var(--border)" }}>
                <button
                  type="button"
                  className="btn btn-sm btn-danger"
                  onClick={() => {
                    resetDemo();
                    setNote("Synthetic demo state reset to canonical G0 baseline.");
                  }}
                >
                  <IconRefresh size={13} />
                  <span>Reset Synthetic Demo State</span>
                </button>
              </div>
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
                            setNote("Opened Upstox login dialog in a new tab. Return here and click Refresh status after approving.");
                          } else {
                            setNote(data.message ?? "Could not start Upstox authorization.");
                          }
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
                          await fetch("/api/v1/providers/upstox/disconnect", { method: "POST" });
                          await loadUpstoxStatus();
                          setNote("Disconnected server-side Upstox token.");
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
