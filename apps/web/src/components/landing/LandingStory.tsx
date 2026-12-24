"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { HeroRobot } from "@/components/hero/HeroRobot";
import {
  IconArrowRight,
  IconBriefcase,
  IconChart,
  IconMessage,
  IconShield,
} from "@/components/ui/Icons";

interface CapabilityPillar {
  title: string;
  summary: string;
  href: string;
  cta: string;
  icon: "chart" | "message" | "wallet";
}

const CAPABILITY_PILLARS: CapabilityPillar[] = [
  {
    title: "Live NSE & BSE Market Explorer",
    summary:
      "Browse 22,925+ Indian equities with real-time Upstox quotes, day change, intraday range, volume, and 247-day OHLC candlestick & area history.",
    href: "/workspace",
    cta: "Open Market Dashboard",
    icon: "chart",
  },
  {
    title: "Grounded AI Research Copilot",
    summary:
      "Ask natural-language questions about any Indian stock or ETF. Replies pull live market quotes first and cite exact prices, timestamps, and risks.",
    href: "/research",
    cta: "Launch AI Research",
    icon: "message",
  },
  {
    title: "INR Capital Split & Portfolio Ledger",
    summary:
      "Plan deterministic whole-share allocations in INR with explicit residual cash, brokerage-free manual ledger tracking, and dated mark-to-market valuation.",
    href: "/portfolio",
    cta: "View Portfolio Ledger",
    icon: "wallet",
  },
];

const WORKFLOW_STEPS = [
  {
    step: "01",
    title: "Live Market Discovery",
    detail:
      "Filter NSE and BSE instruments by symbol, exchange, or price action. Featured bluechips load with live ₹ quotes immediately on page 1.",
  },
  {
    step: "02",
    title: "Direct AI Stock Briefing",
    detail:
      "Ask any question in plain English. Single-stock queries run directly with live Upstox context—fast, grounded, and free of background noise.",
  },
  {
    step: "03",
    title: "Deep Multi-Stock Allocation",
    detail:
      "When you want a structured INR portfolio split across candidates, launch a multi-stage screening run with whole-share math and residual cash.",
  },
  {
    step: "04",
    title: "Read-Only Research Safety",
    detail:
      "RupeeLens never places brokerage orders or moves funds. Every insight helps you decide before you act on your preferred broker.",
  },
];

function PillarIcon({ kind }: { kind: CapabilityPillar["icon"] }) {
  if (kind === "chart") return <IconChart width={20} height={20} />;
  if (kind === "message") return <IconMessage width={20} height={20} />;
  return <IconBriefcase width={20} height={20} />;
}

export function LandingStory() {
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 18);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <div className="landing-root">
      <header className={`landing-nav ${scrolled ? "scrolled" : ""}`}>
        <div className="landing-nav-inner">
          <Link href="/" className="landing-brand">
            <span className="monogram-brand" aria-hidden="true">
              ₹L
            </span>
            <span className="landing-brand-name">RupeeLens</span>
          </Link>

          <nav className="landing-nav-links" aria-label="Landing navigation">
            <a href="#platform" className="landing-nav-link">
              Platform
            </a>
            <a href="#workflow" className="landing-nav-link">
              Workflow
            </a>
            <Link href="/workspace" className="landing-nav-link">
              Markets
            </Link>
            <Link href="/research" className="landing-nav-link">
              AI Copilot
            </Link>
          </nav>

          <div className="landing-nav-actions">
            <Link href="/assets/eq%3ANSE%3AINE002A01018" className="btn-landing-outline">
              Explore Charts
            </Link>
            <Link href="/workspace" className="btn-landing-violet">
              Open Dashboard
              <IconArrowRight width={15} height={15} />
            </Link>
          </div>
        </div>
      </header>

      <main>
        <section className="hero-white-stage" aria-labelledby="hero-heading">
          <div className="hero-copy-col">
            <div className="hero-pill-tag">
              <IconShield width={13} height={13} />
              <span>Indian Equity Research · Live NSE &amp; BSE Data · Read-Only</span>
            </div>

            <h1 id="hero-heading" className="hero-title">
              Clarity before every rupee you invest in India.
            </h1>

            <p className="hero-lead">
              RupeeLens pairs live Upstox market feeds across 22,925+ NSE and BSE stocks with
              grounded AI analysis and whole-share INR portfolio sizing—so you can research,
              compare, and verify every decision before opening your broker.
            </p>

            <div className="hero-cta-row">
              <Link href="/workspace" className="btn-landing-violet btn-landing-lg">
                Launch Live Dashboard
                <IconArrowRight width={16} height={16} />
              </Link>
              <Link href="/research" className="btn-landing-outline btn-landing-lg">
                Ask AI Research Copilot
              </Link>
            </div>

            <div className="hero-live-strip">
              <div>
                <strong>22,925+</strong>
                <span>NSE &amp; BSE instruments</span>
              </div>
              <div>
                <strong>Live ₹</strong>
                <span>Upstox market quotes &amp; OHLC</span>
              </div>
              <div>
                <strong>Whole-Share</strong>
                <span>Exact INR capital allocation</span>
              </div>
            </div>
          </div>

          <div className="hero-robot-pedestal">
            <HeroRobot />
          </div>
        </section>

        <section id="platform" className="landing-band">
          <div className="landing-section">
            <div style={{ maxWidth: 680 }}>
              <div className="eyebrow" style={{ color: "var(--accent)", marginBottom: 8 }}>
                Built for Real Market Research
              </div>
              <h2 className="landing-h2">
                Live Indian market intelligence without brokerage clutter.
              </h2>
              <p className="text-muted" style={{ marginTop: 10, fontSize: 15.5, lineHeight: 1.65 }}>
                Inspect real prices, compare historical candles, chat with an AI analyst grounded in
                live exchange feeds, and track manual holdings in one cohesive light workspace.
              </p>
            </div>

            <div className="landing-pillars">
              {CAPABILITY_PILLARS.map((pillar) => (
                <article key={pillar.title} className="landing-feature-card">
                  <div className="landing-feature-icon" aria-hidden="true">
                    <PillarIcon kind={pillar.icon} />
                  </div>
                  <h3 className="landing-h3">{pillar.title}</h3>
                  <p className="text-muted" style={{ fontSize: 14.5, lineHeight: 1.6, flex: 1 }}>
                    {pillar.summary}
                  </p>
                  <div style={{ marginTop: 16 }}>
                    <Link href={pillar.href} className="btn-landing-outline">
                      {pillar.cta}
                      <IconArrowRight width={14} height={14} />
                    </Link>
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section id="workflow" className="landing-section" style={{ paddingTop: 72, paddingBottom: 84 }}>
          <div style={{ maxWidth: 680, marginBottom: 28 }}>
            <div className="eyebrow" style={{ color: "var(--accent)", marginBottom: 8 }}>
              How It Works
            </div>
            <h2 className="landing-h2">From live ticker discovery to verified conviction.</h2>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
              gap: 18,
            }}
          >
            {WORKFLOW_STEPS.map((item) => (
              <div
                key={item.step}
                className="card"
                style={{ padding: 22, display: "flex", flexDirection: "column", gap: 10 }}
              >
                <span
                  className="mono"
                  style={{
                    fontSize: 12,
                    fontWeight: 700,
                    color: "var(--accent)",
                    letterSpacing: "0.08em",
                  }}
                >
                  STEP {item.step}
                </span>
                <h3 className="landing-h3" style={{ fontSize: 17 }}>
                  {item.title}
                </h3>
                <p className="text-muted" style={{ fontSize: 14, lineHeight: 1.6, margin: 0 }}>
                  {item.detail}
                </p>
              </div>
            ))}
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <div className="landing-footer-inner">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span className="monogram-brand" style={{ width: 28, height: 28, fontSize: 12 }} aria-hidden="true">
              ₹L
            </span>
            <span className="text-muted" style={{ fontSize: 13.5 }}>
              RupeeLens · Private Indian Investment Research · Read-Only Decision Support
            </span>
          </div>
          <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
            <Link href="/workspace" className="landing-nav-link">
              Dashboard
            </Link>
            <Link href="/research" className="landing-nav-link">
              AI Research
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
