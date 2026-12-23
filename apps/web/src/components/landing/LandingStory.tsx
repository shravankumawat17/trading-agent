"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { HeroRobot } from "@/components/hero/HeroRobot";
import {
  IconArrowDown,
  IconArrowRight,
  IconArrowUpRight,
  IconShield,
} from "@/components/ui/Icons";
import { DEMO_RUN_ID, DEMO_SESSION_ID } from "@/lib/demo-fixtures";

interface StageDoc {
  id: string;
  label: string;
  title: string;
  summary: string;
  guarantee: string;
}

const PIPELINE_STAGES: StageDoc[] = [
  {
    id: "01",
    label: "ADMIT",
    title: "Request admission & idempotency",
    summary:
      "Validates capital in INR, investment horizon, permitted product families, and exclusions before opening a durable PostgreSQL run record.",
    guarantee: "Duplicate retries with the same Idempotency-Key never double-schedule work.",
  },
  {
    id: "02",
    label: "PLAN",
    title: "Deterministic research plan",
    summary:
      "Locks the evaluation timestamp, fee assumptions, and stage graph so downstream stages replay from an immutable contract snapshot.",
    guarantee: "No silent drift between initial intake and published report.",
  },
  {
    id: "03",
    label: "SNAPSHOT",
    title: "Point-in-time market snapshot",
    summary:
      "Acquires instrument identities, quotes, OHLC/NAV histories, and source artifacts from the active provider (synthetic fixture or authorized read-only Upstox).",
    guarantee: "Stale or missing observations stay explicit rather than zero-filled.",
  },
  {
    id: "04",
    label: "HARD_FILTER",
    title: "Non-negotiable eligibility gate",
    summary:
      "Applies tradability, whole-share budget affordability, lot size, and freshness rules. Inactive symbols or unaffordable shares are rejected cleanly.",
    guarantee: "Hard exclusions are never overridden by soft narrative scores.",
  },
  {
    id: "05",
    label: "FEATURE_SCREEN",
    title: "Quantitative feature screening",
    summary:
      "Computes deterministic decimal indicators, volatility context, and data-coverage flags across eligible candidates in Python.",
    guarantee: "Browser never fabricates pricing, returns, or screening math.",
  },
  {
    id: "06",
    label: "DEEP_RESEARCH",
    title: "Structured thesis & risk memo",
    summary:
      "Synthesizes thesis drivers, invalidation points, catalysts, and uncertainty statements anchored to retrieved evidence references.",
    guarantee: "Hosted model calls obey owner rights policy and zero-unapproved-spend rules.",
  },
  {
    id: "07",
    label: "COMPARE",
    title: "Cross-candidate ranking",
    summary:
      "Ranks eligible instruments side by side against objective, risk tolerance, and data quality while keeping data-limited items transparent.",
    guarantee: "Shortlisted status preserves original eligibility and reason codes.",
  },
  {
    id: "08",
    label: "ALLOCATE",
    title: "Whole-share INR allocation",
    summary:
      "Constructs a feasible whole-share allocation within your exact INR capital including synthetic fee allowances and explicit residual cash.",
    guarantee: "Residual cash left over is reported verbatim down to the paisa.",
  },
  {
    id: "09",
    label: "VERIFY",
    title: "Evidence & citation audit",
    summary:
      "Checks every candidate claim, digest hash, timestamp, and usage right before marking the run ready for publication.",
    guarantee: "Unverified claims cannot masquerade as confirmed facts.",
  },
  {
    id: "10",
    label: "PUBLISH",
    title: "Immutable report & replay log",
    summary:
      "Commits the versioned report artifact and monotonic SSE event stream so you can pause, resume, inspect provenance, or revise later.",
    guarantee: "Prior versions remain intact when follow-up revisions run.",
  },
];

export function LandingStory() {
  const [scrolled, setScrolled] = useState(false);
  const [activeStageIdx, setActiveStageIdx] = useState(3); // HARD_FILTER showcase by default
  const activeStage = PIPELINE_STAGES[activeStageIdx];

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 36);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <div className="landing-root">
      <header className={`landing-nav ${scrolled ? "scrolled" : ""}`}>
        <Link href="/" className="landing-brand" aria-label="RupeeLens Home">
          <span className="monogram-gold" aria-hidden="true">
            RL
          </span>
          <span className="landing-brand-name">RupeeLens</span>
        </Link>

        <nav className="landing-nav-links" aria-label="Landing sections">
          <a href="#instruments" className="landing-nav-link">
            Instruments
          </a>
          <a href="#pipeline" className="landing-nav-link">
            Engine
          </a>
          <a href="#architecture" className="landing-nav-link">
            Architecture
          </a>
        </nav>

        <div className="landing-nav-actions">
          <Link
            href={`/sessions/${DEMO_SESSION_ID}/runs/${DEMO_RUN_ID}`}
            className="btn-stage-ghost nav-demo-link"
          >
            Sample Report
          </Link>
          <Link href="/workspace" className="btn-stage-gold">
            <span>Enter Workspace</span>
            <IconArrowRight size={15} />
          </Link>
        </div>
      </header>

      <main>
        {/* Full-Viewport 3D Robot Hero */}
        <section className="hero-cinema" aria-label="RupeeLens introduction">
          <HeroRobot />
          <div className="hero-scrim" aria-hidden="true" />

          <div className="hero-overlay">
            <div className="hero-story-block">
              <h1 className="hero-title">
                Quiet precision for Indian capital.
              </h1>
              <p className="hero-lead">
                A private, local-first research studio that screens equities, ETFs, mutual funds,
                and commodity vehicles within your exact INR budget—backing every decision with
                verifiable evidence instead of hype.
              </p>
              <div className="hero-cta-row">
                <Link href="/workspace" className="btn-stage-gold btn-stage-lg">
                  <span>Launch Workspace</span>
                  <IconArrowRight size={16} />
                </Link>
                <Link href="/research" className="btn-stage-ghost btn-stage-lg">
                  <span>Start New Research</span>
                </Link>
              </div>
            </div>
          </div>

          <div className="hero-scroll-hint" aria-hidden="true">
            <IconArrowDown size={13} />
            <span>Scroll to explore</span>
          </div>
        </section>

        {/* Chapter 1: Thesis Statement & Hairline Pillars */}
        <section className="landing-band" aria-label="Platform philosophy">
          <div className="landing-section">
            <p className="landing-statement">
              Built for investors who demand to inspect every exclusion, source digest, and
              rupee of residual cash before taking action.
            </p>

            <div className="landing-pillars">
              <div className="landing-pillar">
                <div className="landing-pillar-title">Private &amp; Read-Only</div>
                <p className="landing-pillar-copy">
                  Runs locally with zero brokerage order placement, zero forced subscriptions, and
                  complete server-side isolation for API credentials.
                </p>
              </div>
              <div className="landing-pillar">
                <div className="landing-pillar-title">Point-in-Time Provenance</div>
                <p className="landing-pillar-copy">
                  Every candidate disposition links to an immutable evidence record with SHA-256
                  digest, retrieval timestamp, and explicit freshness status.
                </p>
              </div>
              <div className="landing-pillar">
                <div className="landing-pillar-title">Asset-Honest Semantics</div>
                <p className="landing-pillar-copy">
                  Equities and ETFs render OHLC candlesticks with volume. Mutual funds render true
                  NAV curves only—never fabricated intraday candles.
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* Chapter 2: Three Investable Families (Asymmetric Editorial Rows) */}
        <section id="instruments" className="landing-section" aria-labelledby="instruments-heading">
          <div className="stack" style={{ gap: 12, maxWidth: 680 }}>
            <h2 id="instruments-heading" className="landing-h2">
              Three asset worlds, modeled with respect for how they actually trade.
            </h2>
            <p style={{ color: "var(--stage-ink-muted)", fontSize: 15.5, lineHeight: 1.6 }}>
              Rather than flattening every product into the same chart, RupeeLens honors lot sizes,
              whole-share affordability, published NAV rules, and underlying commodity benchmarks.
            </p>
          </div>

          <div className="family-rows">
            {/* Row 1: Equities & ETFs */}
            <article className="family-row">
              <div className="stack" style={{ gap: 14 }}>
                <h3 className="landing-h3">Indian Cash Equities &amp; ETFs</h3>
                <p style={{ color: "var(--stage-ink-muted)", fontSize: 15, lineHeight: 1.65 }}>
                  Filter inactive tickers, verify whether a single share fits inside your INR budget
                  plus fee allowances, and inspect crisp OHLC candlestick history paired with daily
                  volume bars and peer comparisons.
                </p>
                <div className="family-links">
                  <Link href="/assets/EQ-A" className="stage-text-link">
                    <span>Inspect EQ-A</span>
                    <IconArrowUpRight size={15} />
                  </Link>
                  <Link href="/assets/ETF-A" className="stage-text-link">
                    <span>Inspect ETF-A</span>
                    <IconArrowUpRight size={15} />
                  </Link>
                </div>
              </div>

              <div className="family-visual" aria-hidden="true">
                <div className="row-between" style={{ marginBottom: 18 }}>
                  <div>
                    <div style={{ fontSize: 13, fontWeight: 600, color: "var(--stage-ink)" }}>EQ-A</div>
                    <div style={{ fontSize: 11.5, color: "var(--stage-ink-subtle)" }}>
                      Synthetic OHLC · Daily
                    </div>
                  </div>
                  <div style={{ textAlign: "right" }}>
                    <div className="tabular" style={{ fontSize: 17, fontWeight: 600, color: "var(--stage-ink)" }}>
                      ₹900.00
                    </div>
                    <div style={{ fontSize: 11.5, color: "var(--pos-fg)" }}>+0.11%</div>
                  </div>
                </div>
                <svg viewBox="0 0 420 140" aria-hidden="true" style={{ width: "100%", height: "auto", display: "block" }}>
                  <line x1="0" y1="30" x2="420" y2="30" stroke="rgba(245,242,235,0.06)" strokeDasharray="3 4" />
                  <line x1="0" y1="70" x2="420" y2="70" stroke="rgba(245,242,235,0.06)" strokeDasharray="3 4" />
                  <line x1="0" y1="110" x2="420" y2="110" stroke="rgba(245,242,235,0.06)" strokeDasharray="3 4" />
                  {[
                    { x: 35, h: 42, l: 102, o: 84, c: 62, up: true },
                    { x: 85, h: 46, l: 96, o: 62, c: 76, up: false },
                    { x: 135, h: 36, l: 88, o: 76, c: 54, up: true },
                    { x: 185, h: 30, l: 80, o: 54, c: 44, up: true },
                    { x: 235, h: 38, l: 92, o: 44, c: 66, up: false },
                    { x: 285, h: 28, l: 74, o: 66, c: 42, up: true },
                    { x: 335, h: 22, l: 64, o: 42, c: 34, up: true },
                    { x: 385, h: 18, l: 58, o: 34, c: 28, up: true },
                  ].map((d) => {
                    const color = d.up ? "#44c194" : "#d4af6a";
                    const top = Math.min(d.o, d.c);
                    const bh = Math.max(Math.abs(d.c - d.o), 6);
                    return (
                      <g key={d.x}>
                        <line x1={d.x} y1={d.h} x2={d.x} y2={d.l} stroke={color} strokeWidth="1.8" />
                        <rect
                          x={d.x - 11}
                          y={top}
                          width="22"
                          height={bh}
                          rx="2"
                          fill={d.up ? color : "#0b0f16"}
                          stroke={color}
                          strokeWidth="1.6"
                        />
                        <rect
                          x={d.x - 9}
                          y={136 - (d.up ? 16 : 10)}
                          width="18"
                          height={d.up ? 16 : 10}
                          rx="1.5"
                          fill={color}
                          opacity="0.22"
                        />
                      </g>
                    );
                  })}
                </svg>
              </div>
            </article>

            {/* Row 2: Open-Ended Mutual Funds */}
            <article className="family-row reverse">
              <div className="stack" style={{ gap: 14 }}>
                <h3 className="landing-h3">Open-Ended Mutual Funds</h3>
                <p style={{ color: "var(--stage-ink-muted)", fontSize: 15, lineHeight: 1.65 }}>
                  Mutual funds settle at end-of-day applicable NAV, not intraday order books.
                  RupeeLens presents smooth NAV history curves alongside minimum purchase
                  thresholds and plan context—with zero synthetic candles.
                </p>
                <div className="family-links">
                  <Link href="/assets/MF-A" className="stage-text-link">
                    <span>Inspect MF-A</span>
                    <IconArrowUpRight size={15} />
                  </Link>
                </div>
              </div>

              <div className="family-visual" aria-hidden="true">
                <div className="row-between" style={{ marginBottom: 18 }}>
                  <div>
                    <div style={{ fontSize: 13, fontWeight: 600, color: "var(--stage-ink)" }}>MF-A</div>
                    <div style={{ fontSize: 11.5, color: "var(--stage-ink-subtle)" }}>
                      Published NAV Series · Line only
                    </div>
                  </div>
                  <div style={{ textAlign: "right" }}>
                    <div className="tabular" style={{ fontSize: 17, fontWeight: 600, color: "var(--stage-ink)" }}>
                      ₹250.00
                    </div>
                    <div style={{ fontSize: 11.5, color: "var(--pos-fg)" }}>+0.40%</div>
                  </div>
                </div>
                <svg viewBox="0 0 420 140" aria-hidden="true" style={{ width: "100%", height: "auto", display: "block" }}>
                  <defs>
                    <linearGradient id="land-nav-fill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#d4af6a" stopOpacity="0.32" />
                      <stop offset="100%" stopColor="#d4af6a" stopOpacity="0" />
                    </linearGradient>
                  </defs>
                  <line x1="0" y1="35" x2="420" y2="35" stroke="rgba(245,242,235,0.06)" strokeDasharray="3 4" />
                  <line x1="0" y1="80" x2="420" y2="80" stroke="rgba(245,242,235,0.06)" strokeDasharray="3 4" />
                  <path
                    d="M 10 112 C 65 104, 92 92, 145 84 C 198 76, 232 90, 285 58 C 330 32, 368 40, 410 24 L 410 132 L 10 132 Z"
                    fill="url(#land-nav-fill)"
                  />
                  <path
                    d="M 10 112 C 65 104, 92 92, 145 84 C 198 76, 232 90, 285 58 C 330 32, 368 40, 410 24"
                    fill="none"
                    stroke="#e6c88a"
                    strokeWidth="2.5"
                    strokeLinecap="round"
                  />
                  <circle cx="410" cy="24" r="5" fill="#e6c88a" />
                  <circle cx="410" cy="24" r="10" fill="#e6c88a" opacity="0.2" />
                </svg>
              </div>
            </article>

            {/* Row 3: Commodity ETFs & FoFs */}
            <article className="family-row">
              <div className="stack" style={{ gap: 14 }}>
                <h3 className="landing-h3">Commodity ETFs &amp; Funds of Funds</h3>
                <p style={{ color: "var(--stage-ink-muted)", fontSize: 15, lineHeight: 1.65 }}>
                  Explicitly separates the investable INR vehicle you hold from the underlying
                  precious-metal benchmark driving it—making tracking differences, structure, and
                  liquidity constraints unmistakable.
                </p>
                <div className="family-links">
                  <Link href="/assets/GOLD-A" className="stage-text-link">
                    <span>Inspect GOLD-A (ETF)</span>
                    <IconArrowUpRight size={15} />
                  </Link>
                  <Link href="/assets/GOLD-F" className="stage-text-link">
                    <span>Inspect GOLD-F (FoF)</span>
                    <IconArrowUpRight size={15} />
                  </Link>
                </div>
              </div>

              <div className="family-visual" aria-hidden="true">
                <div className="stack" style={{ gap: 14 }}>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      padding: "14px 16px",
                      borderRadius: 10,
                      border: "1px solid rgba(212,175,106,0.34)",
                      background: "rgba(212,175,106,0.08)",
                    }}
                  >
                    <div>
                      <div style={{ fontSize: 13.5, fontWeight: 600, color: "var(--gold-bright)" }}>
                        Investable INR Vehicle
                      </div>
                      <div style={{ fontSize: 12, color: "var(--stage-ink-muted)" }}>
                        GOLD-A (ETF · OHLC) · GOLD-F (FoF · NAV)
                      </div>
                    </div>
                    <span className="mono" style={{ fontSize: 12, color: "var(--gold-bright)" }}>
                      HELD
                    </span>
                  </div>
                  <div
                    style={{
                      textAlign: "center",
                      fontSize: 11.5,
                      color: "var(--stage-ink-subtle)",
                      letterSpacing: "0.06em",
                      textTransform: "uppercase",
                    }}
                  >
                    Tracked against separate input
                  </div>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      padding: "14px 16px",
                      borderRadius: 10,
                      border: "1px solid rgba(245,242,235,0.12)",
                      background: "rgba(255,255,255,0.025)",
                    }}
                  >
                    <div>
                      <div style={{ fontSize: 13.5, fontWeight: 600, color: "var(--stage-ink)" }}>
                        Underlying Benchmark / Spot
                      </div>
                      <div style={{ fontSize: 12, color: "var(--stage-ink-muted)" }}>
                        Domestic gold price reference series
                      </div>
                    </div>
                    <span className="mono" style={{ fontSize: 12, color: "var(--stage-ink-muted)" }}>
                      INPUT
                    </span>
                  </div>
                </div>
              </div>
            </article>
          </div>
        </section>

        {/* Chapter 3: Interactive 10-Stage Durable Research Engine */}
        <section id="pipeline" className="landing-band" aria-labelledby="pipeline-heading">
          <div className="landing-section">
            <div className="stack" style={{ gap: 12, maxWidth: 680 }}>
              <h2 id="pipeline-heading" className="landing-h2">
                Ten durable stages from raw request to verified report.
              </h2>
              <p style={{ color: "var(--stage-ink-muted)", fontSize: 15.5, lineHeight: 1.6 }}>
                Select any stage in the actual contract DAG to inspect how RupeeLens keeps
                research repeatable, auditable, and resistant to fabricated claims.
              </p>
            </div>

            <div className="dag-rail" role="tablist" aria-label="Research pipeline stages">
              {PIPELINE_STAGES.map((st, idx) => (
                <button
                  key={st.label}
                  type="button"
                  role="tab"
                  aria-selected={activeStageIdx === idx}
                  className={`dag-step-btn ${activeStageIdx === idx ? "active" : ""}`}
                  onClick={() => setActiveStageIdx(idx)}
                >
                  <span className="dag-step-index">{st.id}</span>
                  <span className="dag-step-name">{st.label}</span>
                </button>
              ))}
            </div>

            <div className="dag-detail-panel" role="tabpanel">
              <div className="stack" style={{ gap: 10 }}>
                <span className="mono" style={{ color: "var(--gold)", fontSize: 12.5 }}>
                  Stage {activeStage.id} · {activeStage.label}
                </span>
                <h3 className="landing-h3">{activeStage.title}</h3>
                <p style={{ color: "var(--stage-ink-muted)", fontSize: 15, lineHeight: 1.65 }}>
                  {activeStage.summary}
                </p>
              </div>
              <div
                style={{
                  padding: "20px 22px",
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--stage-border-strong)",
                  background: "var(--accent-soft)",
                  display: "flex",
                  flexDirection: "column",
                  gap: 8,
                }}
              >
                <div className="row" style={{ gap: 8, color: "var(--gold-bright)", fontSize: 12.5, fontWeight: 600 }}>
                  <IconShield size={15} />
                  <span>Contract Guarantee</span>
                </div>
                <p style={{ color: "var(--stage-ink)", fontSize: 13.5, lineHeight: 1.58 }}>
                  {activeStage.guarantee}
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* Chapter 4: Private Ledger & Read-Only Architecture */}
        <section id="architecture" className="landing-section" aria-labelledby="arch-heading">
          <div className="stack" style={{ gap: 12, maxWidth: 680 }}>
            <h2 id="arch-heading" className="landing-h2">
              Your actual fills stay strictly separated from research scenarios.
            </h2>
            <p style={{ color: "var(--stage-ink-muted)", fontSize: 15.5, lineHeight: 1.6 }}>
              Re-running a thesis never rewrites history. Manual ledger entries, FIFO valuation
              math, and Upstox read-only authorization live securely on your own backend.
            </p>
          </div>

          <div className="arch-split">
            <div className="arch-panel">
              <div className="row-between">
                <h3 className="landing-h3">Golden Fixture Ledger</h3>
                <span className="mono" style={{ fontSize: 11.5, color: "var(--gold)" }}>
                  SYNTHETIC
                </span>
              </div>
              <div>
                <div className="ledger-demo-row">
                  <span style={{ color: "var(--stage-ink-muted)" }}>Market Value (EQ-A × 4 @ ₹925)</span>
                  <strong className="tabular" style={{ color: "var(--stage-ink)" }}>
                    ₹3,700.00
                  </strong>
                </div>
                <div className="ledger-demo-row">
                  <span style={{ color: "var(--stage-ink-muted)" }}>Cost Basis (incl. ₹10.00 fee)</span>
                  <strong className="tabular" style={{ color: "var(--stage-ink)" }}>
                    ₹3,630.00
                  </strong>
                </div>
                <div className="ledger-demo-row">
                  <span style={{ color: "var(--stage-ink-muted)" }}>Unrealized P&amp;L</span>
                  <strong className="tabular" style={{ color: "var(--pos-fg)" }}>
                    ▲ ₹70.00
                  </strong>
                </div>
                <div className="ledger-demo-row">
                  <span style={{ color: "var(--stage-ink-muted)" }}>Planned Allocation Residual</span>
                  <strong className="tabular" style={{ color: "var(--gold-bright)" }}>
                    ₹180.00
                  </strong>
                </div>
              </div>
              <div style={{ marginTop: "auto" }}>
                <Link href="/portfolio" className="stage-text-link">
                  <span>Open Portfolio Ledger</span>
                  <IconArrowRight size={15} />
                </Link>
              </div>
            </div>

            <div className="arch-panel">
              <div className="row-between">
                <h3 className="landing-h3">Local-First Architecture</h3>
                <span className="mono" style={{ fontSize: 11.5, color: "var(--gold)" }}>
                  READ-ONLY
                </span>
              </div>
              <div>
                <div className="ledger-demo-row">
                  <span style={{ color: "var(--stage-ink-muted)" }}>Persistence</span>
                  <strong style={{ color: "var(--stage-ink)" }}>PostgreSQL 16 + Durable Worker</strong>
                </div>
                <div className="ledger-demo-row">
                  <span style={{ color: "var(--stage-ink-muted)" }}>Offline Mode</span>
                  <strong style={{ color: "var(--stage-ink)" }}>Deterministic G0 Fixtures</strong>
                </div>
                <div className="ledger-demo-row">
                  <span style={{ color: "var(--stage-ink-muted)" }}>Market Data Adapter</span>
                  <strong style={{ color: "var(--stage-ink)" }}>Upstox OAuth 2.0 (Server-Side)</strong>
                </div>
                <div className="ledger-demo-row">
                  <span style={{ color: "var(--stage-ink-muted)" }}>Brokerage Execution</span>
                  <strong style={{ color: "var(--stage-ink)" }}>Disabled by Design</strong>
                </div>
              </div>
              <div style={{ marginTop: "auto" }}>
                <Link href="/settings" className="stage-text-link">
                  <span>Configure Data &amp; Upstox</span>
                  <IconArrowRight size={15} />
                </Link>
              </div>
            </div>
          </div>
        </section>

        {/* Closing Stage CTA */}
        <section className="landing-closing" aria-label="Enter workspace">
          <h2 className="landing-h2" style={{ maxWidth: "18ch" }}>
            Ready to inspect your next allocation?
          </h2>
          <p style={{ color: "var(--stage-ink-muted)", fontSize: 16, maxWidth: "46ch" }}>
            Step into the workspace in offline synthetic mode right away, or connect your local
            PostgreSQL engine and read-only Upstox credentials inside Settings.
          </p>
          <div className="hero-cta-row" style={{ justifyContent: "center" }}>
            <Link href="/workspace" className="btn-stage-gold btn-stage-lg">
              <span>Launch Workspace</span>
              <IconArrowRight size={16} />
            </Link>
            <Link href="/research" className="btn-stage-ghost btn-stage-lg">
              <span>Open Research Composer</span>
            </Link>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <div className="landing-footer-inner">
          <div className="landing-brand">
            <span className="monogram-gold" aria-hidden="true">
              RL
            </span>
            <div>
              <div style={{ fontWeight: 600, fontSize: 14, color: "var(--stage-ink)" }}>RupeeLens</div>
              <div style={{ fontSize: 12, color: "var(--stage-ink-subtle)" }}>
                Private Indian investment research · No investment advice or live orders.
              </div>
            </div>
          </div>
          <div className="row" style={{ gap: 22 }}>
            <Link href="/workspace" className="landing-nav-link">
              Workspace
            </Link>
            <Link href="/research" className="landing-nav-link">
              Research
            </Link>
            <Link href="/assets/EQ-A" className="landing-nav-link">
              Explorer
            </Link>
            <Link href="/portfolio" className="landing-nav-link">
              Portfolio
            </Link>
            <Link href="/settings" className="landing-nav-link">
              Settings
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
