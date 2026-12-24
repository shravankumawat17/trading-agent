"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { HeroRobot } from "@/components/hero/HeroRobot";
import {
  AnimeSvgChartDraw,
  BlurTextReveal,
  ClickSparkLayer,
  MarketTickerMarquee,
  ShinyBadge,
  SplitTextReveal,
  SvgFlipCard,
  TiltSpringCard,
} from "@/components/motion/MotionPrimitives";
import { SmoothScroll } from "@/components/motion/SmoothScroll";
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
      "Browse supported Indian cash equities and ETFs with Upstox quotes, daily OHLC candlestick charts, volume bars, and instant ISIN or symbol search.",
    href: "/workspace",
    cta: "Open Market Dashboard",
    icon: "chart",
  },
  {
    title: "Grounded AI Research Copilot",
    summary:
      "Ask natural-language questions about Indian stocks and ETFs. Replies pull market observations first and cite persisted evidence records.",
    href: "/research",
    cta: "Launch AI Research",
    icon: "message",
  },
  {
    title: "INR Capital Split & Portfolio Ledger",
    summary:
      "Plan deterministic whole-share allocations in INR with explicit residual cash, manual ledger tracking, and dated mark-to-market valuation.",
    href: "/portfolio",
    cta: "View Portfolio Ledger",
    icon: "wallet",
  },
];

const WORKFLOW_STEPS: Array<{
  step: string;
  title: string;
  summary: string;
  proofTitle: string;
  proofDetail: string;
  svgKind: "radar" | "pulse" | "layers" | "shield";
}> = [
  {
    step: "01",
    title: "Market Snapshot & Eligibility",
    summary:
      "Filter NSE and BSE cash equities and ETFs by symbol or exchange. Non-equity debt rows are excluded from equity rankings.",
    proofTitle: "Bounded Snapshot Scope",
    proofDetail:
      "Acquires quotes and daily history for up to 20 affordable candidates in canonical ID order with explicit freshness timestamps.",
    svgKind: "radar",
  },
  {
    step: "02",
    title: "Data-Rights Model Routing",
    summary:
      "Restricted provider data and private portfolio context stay on the permitted local path; hosted inference runs only on permitted inputs.",
    proofTitle: "Shared Rights Enforcement",
    proofDetail:
      "Source usage rights are checked before every model call; unavailable local models return honest data-only or error states.",
    svgKind: "pulse",
  },
  {
    step: "03",
    title: "Deterministic INR Allocation",
    summary:
      "Run a structured 10-stage PostgreSQL scan to compute whole-share unit counts, fee allowances, and residual INR cash.",
    proofTitle: "Reproducible Stage Graph",
    proofDetail:
      "Each stage persists immutable artifacts and audit events so reports, rejections, and residual cash remain inspectable.",
    svgKind: "layers",
  },
  {
    step: "04",
    title: "Read-Only Research Safety",
    summary:
      "RupeeLens never places brokerage orders or moves funds. Every insight helps you decide before opening your external broker.",
    proofTitle: "No Order Execution",
    proofDetail:
      "Brokerage execution endpoints are omitted by design; manual fills are tracked separately in your private ledger.",
    svgKind: "shield",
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
    <ClickSparkLayer>
      <div className="landing-root">
        <SmoothScroll showProgress />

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
            <ShinyBadge>
              <IconShield width={13} height={13} />
              <span>Indian Equity Research · Live NSE &amp; BSE Data · Read-Only</span>
            </ShinyBadge>

            <SplitTextReveal
              as="h1"
              className="hero-title"
              text="Clarity before every rupee you invest in India."
              staggerMs={45}
              immediate
            />

            <p className="hero-lead">
              RupeeLens pairs Upstox cash-market feeds across NSE and BSE equities and ETFs with
              data-rights-aware AI analysis and whole-share INR portfolio sizing—so you can research
              and verify decisions before opening your broker.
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
                <strong>NSE &amp; BSE</strong>
                <span>Cash equities &amp; ETFs</span>
              </div>
              <div>
                <strong>Live ₹</strong>
                <span>Upstox quotes &amp; daily OHLC</span>
              </div>
              <div>
                <strong>Whole-Share</strong>
                <span>Deterministic INR sizing</span>
              </div>
            </div>
          </div>

          <div className="hero-robot-pedestal" data-parallax="active">
            <HeroRobot />
          </div>
        </section>

        <MarketTickerMarquee />

        <section id="platform" className="landing-band">
          <div className="landing-section">
            <div style={{ maxWidth: 680 }}>
              <div className="eyebrow" style={{ color: "var(--accent)", marginBottom: 8 }}>
                Built for Real Market Research
              </div>
              <SplitTextReveal
                as="h2"
                className="landing-h2"
                text="Live Indian market intelligence without brokerage clutter."
                staggerMs={36}
              />
              <BlurTextReveal
                as="p"
                className="text-muted"
                text="Inspect real prices, compare historical candles, chat with an AI analyst grounded in live exchange feeds, and track manual holdings in one cohesive light workspace."
                staggerMs={20}
              />
            </div>

            <div className="landing-pillars">
              {CAPABILITY_PILLARS.map((pillar, index) => (
                <TiltSpringCard key={pillar.title} className="landing-feature-card" maxTilt={4}>
                  <div className="landing-feature-icon" aria-hidden="true">
                    <PillarIcon kind={pillar.icon} />
                  </div>
                  <h3 className="landing-h3">{pillar.title}</h3>
                  <p className="text-muted" style={{ fontSize: 14.5, lineHeight: 1.6, flex: 1 }}>
                    {pillar.summary}
                  </p>
                  {index === 0 && (
                    <div style={{ marginTop: 10, padding: "8px 10px", borderRadius: 12, background: "var(--bg-canvas)", border: "1px solid var(--border)" }}>
                      <AnimeSvgChartDraw />
                    </div>
                  )}
                  <div style={{ marginTop: 16 }}>
                    <Link href={pillar.href} className="btn-landing-outline">
                      {pillar.cta}
                      <IconArrowRight width={14} height={14} />
                    </Link>
                  </div>
                </TiltSpringCard>
              ))}
            </div>
          </div>
        </section>

        <section id="workflow" className="landing-section" style={{ paddingTop: 72, paddingBottom: 84 }}>
          <div style={{ maxWidth: 680, marginBottom: 28 }}>
            <div className="eyebrow" style={{ color: "var(--accent)", marginBottom: 8 }}>
              Interactive Pipeline Guarantees
            </div>
            <SplitTextReveal
              as="h2"
              className="landing-h2"
              text="From live ticker discovery to verified conviction."
              staggerMs={36}
            />
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(250px, 1fr))",
              gap: 18,
            }}
          >
            {WORKFLOW_STEPS.map((item) => (
              <SvgFlipCard
                key={item.step}
                step={item.step}
                title={item.title}
                summary={item.summary}
                proofTitle={item.proofTitle}
                proofDetail={item.proofDetail}
                svgKind={item.svgKind}
              />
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
    </ClickSparkLayer>
  );
}
