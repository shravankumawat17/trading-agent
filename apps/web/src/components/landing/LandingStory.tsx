"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { HeroRobot } from "@/components/hero/HeroRobot";
import { OUTVIS_BRAND, OutvisIcon, OutvisWordmark } from "@/components/brand/OutvisLogo";
import {
  AnimeSvgChartDraw,
  BlurTextReveal,
  ClickSparkLayer,
  MarketTickerMarquee,
  SplitTextReveal,
  SvgFlipCard,
} from "@/components/motion/MotionPrimitives";
import { SmoothScroll } from "@/components/motion/SmoothScroll";
import {
  IconArrowRight,
  IconArrowUpRight,
  IconBriefcase,
  IconChart,
  IconCheck,
  IconMessage,
  IconShield,
} from "@/components/ui/Icons";

type AssetCategory = "equities" | "etfs" | "funds" | "commodities";

interface PreviewInstrument {
  symbol: string;
  name: string;
  venue: string;
  price: string;
  change: string;
  positive: boolean;
  freshness: string;
  horizon: string;
  disposition: "Eligible" | "Watch";
  note: string;
}

const CATEGORY_TABS: Array<{ id: AssetCategory; label: string }> = [
  { id: "equities", label: "Equities" },
  { id: "etfs", label: "ETFs" },
  { id: "funds", label: "Mutual Funds" },
  { id: "commodities", label: "Commodities" },
];

const PREVIEW_UNIVERSE: Record<AssetCategory, PreviewInstrument[]> = {
  equities: [
    {
      symbol: "RELIANCE",
      name: "Reliance Industries Ltd.",
      venue: "NSE · Equity",
      price: "₹1,228.20",
      change: "-0.55%",
      positive: false,
      freshness: "Verified EOD",
      horizon: "12–36M",
      disposition: "Eligible",
      note: "Whole-share sizing verified against INR budget with liquidity and freshness checks passed.",
    },
    {
      symbol: "HDFCBANK",
      name: "HDFC Bank Ltd.",
      venue: "NSE · Equity",
      price: "₹1,659.85",
      change: "+0.62%",
      positive: true,
      freshness: "Verified EOD",
      horizon: "12–36M",
      disposition: "Eligible",
      note: "Large-cap banking leader with full OHLC coverage and deterministic lot feasibility.",
    },
    {
      symbol: "TCS",
      name: "Tata Consultancy Services",
      venue: "NSE · Equity",
      price: "₹3,522.10",
      change: "+0.43%",
      positive: true,
      freshness: "Verified EOD",
      horizon: "12–36M",
      disposition: "Eligible",
      note: "Cash-generative IT services benchmark; evaluated for unit affordability and fee allowance.",
    },
    {
      symbol: "INFY",
      name: "Infosys Ltd.",
      venue: "BSE / NSE",
      price: "₹1,548.40",
      change: "-0.18%",
      positive: false,
      freshness: "Verified EOD",
      horizon: "6–24M",
      disposition: "Watch",
      note: "Tracked on watchlist with dated observation marks and explicit evidence boundaries.",
    },
  ],
  etfs: [
    {
      symbol: "NIFTYBEES",
      name: "Nippon India ETF Nifty 50",
      venue: "NSE · ETF",
      price: "₹264.15",
      change: "+0.48%",
      positive: true,
      freshness: "Verified EOD",
      horizon: "24M+",
      disposition: "Eligible",
      note: "Low-ticket whole-unit index exposure ideal for minimizing residual INR cash.",
    },
    {
      symbol: "BANKBEES",
      name: "Nippon India ETF Bank BeES",
      venue: "NSE · ETF",
      price: "₹512.70",
      change: "+0.71%",
      positive: true,
      freshness: "Verified EOD",
      horizon: "12–24M",
      disposition: "Eligible",
      note: "Sectoral banking basket with tight spread and consistent daily exchange volume.",
    },
    {
      symbol: "JUNIORBEES",
      name: "Nippon India ETF Nifty Next 50",
      venue: "NSE · ETF",
      price: "₹698.30",
      change: "-0.22%",
      positive: false,
      freshness: "Verified EOD",
      horizon: "24M+",
      disposition: "Eligible",
      note: "Mid-to-large cap diversification candidate with full historical OHLC series.",
    },
  ],
  funds: [
    {
      symbol: "PPFCF",
      name: "Parag Parikh Flexi Cap",
      venue: "AMFI · Direct",
      price: "₹84.62",
      change: "+0.34%",
      positive: true,
      freshness: "Latest NAV",
      horizon: "36M+",
      disposition: "Eligible",
      note: "Dated NAV series tracked separately from intraday equities with explicit lag labeling.",
    },
    {
      symbol: "UTI-N50",
      name: "UTI Nifty 50 Index Fund",
      venue: "AMFI · Direct",
      price: "₹162.18",
      change: "+0.45%",
      positive: true,
      freshness: "Latest NAV",
      horizon: "36M+",
      disposition: "Eligible",
      note: "Core index vehicle compared against ETF alternatives on expense and tracking.",
    },
    {
      symbol: "HDFC-MC",
      name: "HDFC Mid-Cap Opportunities",
      venue: "AMFI · Direct",
      price: "₹191.04",
      change: "-0.14%",
      positive: false,
      freshness: "Latest NAV",
      horizon: "36M+",
      disposition: "Watch",
      note: "Higher volatility sleeve flagged with horizon suitability and drawdown context.",
    },
  ],
  commodities: [
    {
      symbol: "GOLDBEES",
      name: "Nippon India ETF Gold BeES",
      venue: "NSE · Gold ETF",
      price: "₹66.85",
      change: "+0.52%",
      positive: true,
      freshness: "Verified EOD",
      horizon: "12–36M",
      disposition: "Eligible",
      note: "Defensive gold allocation vehicle sized in whole units alongside equity sleeves.",
    },
    {
      symbol: "SILVERBEES",
      name: "Nippon India Silver ETF",
      venue: "NSE · Silver ETF",
      price: "₹91.40",
      change: "+0.89%",
      positive: true,
      freshness: "Verified EOD",
      horizon: "12–24M",
      disposition: "Eligible",
      note: "Precious metals satellite exposure with transparent fee and unit math.",
    },
  ],
};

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
    title: "Universe & Freshness Screening",
    summary:
      "Check tradability, affordability against your INR budget, and quote freshness before ranking eligible candidates.",
    proofTitle: "Explicit Dispositions",
    proofDetail:
      "Every instrument is marked eligible, excluded, or data-limited with a reproducible reason rather than silently dropped.",
    svgKind: "radar",
  },
  {
    step: "02",
    title: "Data-Rights Model Routing",
    summary:
      "Private portfolio context and restricted market feeds stay local; unavailable providers or models surface honest status.",
    proofTitle: "Shared Rights Enforcement",
    proofDetail:
      "Source usage rights are checked before every model call; unavailable models return data-only or error states.",
    svgKind: "pulse",
  },
  {
    step: "03",
    title: "Whole-Share INR Sizing",
    summary:
      "Compute feasible whole-unit allocations, fee allowances, and residual INR cash for your horizon and risk preference.",
    proofTitle: "Deterministic Ledger Math",
    proofDetail:
      "Each stage persists immutable artifacts and audit events so allocations, near-misses, and residual cash remain inspectable.",
    svgKind: "layers",
  },
  {
    step: "04",
    title: "External Execution Boundary",
    summary:
      "Outvis never places brokerage orders or moves funds. You decide here and execute through your own broker.",
    proofTitle: "Read-Only Decision Support",
    proofDetail:
      "Brokerage execution endpoints are omitted by design; manual fills are tracked separately in your private ledger.",
    svgKind: "shield",
  },
];

export function LandingStory() {
  const [scrolled, setScrolled] = useState(false);
  const [activeCategory, setActiveCategory] = useState<AssetCategory>("equities");
  const [selectedSymbol, setSelectedSymbol] = useState<string>("RELIANCE");

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 18);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const instruments = PREVIEW_UNIVERSE[activeCategory];
  const activeInstrument =
    instruments.find((item) => item.symbol === selectedSymbol) ?? instruments[0];

  const handleCategoryChange = (category: AssetCategory) => {
    setActiveCategory(category);
    setSelectedSymbol(PREVIEW_UNIVERSE[category][0].symbol);
  };

  const handleHeroPointerMove = (e: React.PointerEvent<HTMLElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * 100;
    const y = ((e.clientY - rect.top) / rect.height) * 100;
    e.currentTarget.style.setProperty("--hero-mx", `${x.toFixed(2)}%`);
    e.currentTarget.style.setProperty("--hero-my", `${y.toFixed(2)}%`);
  };

  return (
    <ClickSparkLayer>
      <div className="landing-root" id="top">
        <SmoothScroll showProgress />

        <header className={`landing-nav ${scrolled ? "scrolled" : "over-hero"}`}>
          <div className="landing-nav-inner">
            <Link href="/" className="landing-brand" aria-label={`${OUTVIS_BRAND.name} — ${OUTVIS_BRAND.tagline}`}>
              <OutvisWordmark height={24} className="landing-brand-wordmark" />
              <span className="landing-brand-divider" aria-hidden="true" />
              <span className="landing-brand-tagline">{OUTVIS_BRAND.tagline}</span>
            </Link>

            <nav className="landing-nav-links" aria-label="Landing navigation">
              <a href="#markets" className="landing-nav-link">
                Screener
              </a>
              <a href="#platform" className="landing-nav-link">
                Architecture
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
              <Link href="/workspace" className="btn-landing-outline btn-nav-secondary">
                Dashboard
              </Link>
              <Link href="/research" className="btn-landing-violet">
                Launch AI Agent
                <IconArrowRight width={15} height={15} />
              </Link>
            </div>
          </div>
        </header>

        <main>
          {/* 1. Hero — Full-Bleed Obsidian + Electric Violet Stage with Background 3D Robot */}
          <section
            className="hero-obsidian-stage"
            aria-label="Outvis Hero"
            onPointerMove={handleHeroPointerMove}
          >
            <div className="hero-robot-backdrop" data-parallax="active">
              <HeroRobot />
            </div>
            <div className="hero-stage-vignette" aria-hidden="true" />

            <div className="hero-stage-inner">
              <div className="hero-copy-col">
                <div className="hero-brand-callout">
                  <span className="hero-brand-icon-pill" aria-hidden="true">
                    <OutvisIcon size={16} />
                  </span>
                  <span className="hero-brand-callout-tagline">{OUTVIS_BRAND.tagline}</span>
                  <span className="hero-brand-callout-sep" aria-hidden="true">·</span>
                  <span className="hero-brand-callout-sub">Autonomous AI Research · Indian Markets</span>
                </div>

                <SplitTextReveal
                  as="h1"
                  className="hero-title hero-title-obsidian"
                  text="Your AI Research Agent for every rupee you invest in India."
                  staggerMs={45}
                  immediate
                />

                <p className="hero-lead hero-lead-obsidian">
                  An autonomous research agent that screens NSE &amp; BSE equities, ETFs, mutual
                  funds, and commodity vehicles—verifying data freshness, comparing evidence, and
                  sizing whole-unit INR allocations with full citations.
                </p>

                <div className="hero-cta-row">
                  <Link href="/research" className="btn-landing-violet btn-landing-lg">
                    Launch AI Research Agent
                    <IconArrowRight width={16} height={16} />
                  </Link>
                  <Link href="/workspace" className="btn-landing-ghost">
                    Explore Market Workspace
                  </Link>
                </div>

                <div className="hero-live-strip hero-live-strip-obsidian">
                  <div>
                    <strong>Autonomous Agent</strong>
                    <span>Screens, compares &amp; verifies evidence</span>
                  </div>
                  <div>
                    <strong>Whole-Unit INR</strong>
                    <span>Deterministic sizing &amp; residual cash</span>
                  </div>
                  <div>
                    <strong>Read-Only</strong>
                    <span>No brokerage execution</span>
                  </div>
                </div>
              </div>
            </div>
          </section>

          <MarketTickerMarquee />

          {/* 1b. Royal Plum 4x2 Asset & Capability Grid (Upstox-inspired) */}
          <section className="plum-options-band" aria-label="Supported asset classes and research capabilities">
            <div className="plum-options-inner">
              <div className="plum-options-head">
                <h2 className="plum-options-title">
                  One Research Desk. Multiple Indian Assets.
                </h2>
                <Link href="/research" className="plum-cta-dark">
                  Start Research
                  <IconArrowRight width={15} height={15} />
                </Link>
              </div>

              <div className="plum-options-grid">
                <Link href="/workspace" className="plum-option-card">
                  <svg width="46" height="46" viewBox="0 0 48 48" fill="none" aria-hidden="true">
                    <rect x="8" y="14" width="32" height="24" rx="4" fill="#FFF1E6" stroke="#111827" strokeWidth="1.6" />
                    <path d="M8 20h32" stroke="#111827" strokeWidth="1.6" />
                    <circle cx="19" cy="30" r="4" fill="#F97316" fillOpacity="0.35" stroke="#111827" strokeWidth="1.5" />
                    <circle cx="29" cy="30" r="4" fill="#542583" fillOpacity="0.25" stroke="#111827" strokeWidth="1.5" />
                  </svg>
                  <span className="plum-option-label">Mutual Funds</span>
                </Link>

                <Link href="/workspace" className="plum-option-card">
                  <svg width="46" height="46" viewBox="0 0 48 48" fill="none" aria-hidden="true">
                    <rect x="7" y="10" width="34" height="26" rx="4" fill="#F0FDF4" stroke="#111827" strokeWidth="1.6" />
                    <path d="M13 28l7-7 6 5 9-10" stroke="#059669" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
                    <circle cx="35" cy="16" r="2.5" fill="#059669" />
                  </svg>
                  <span className="plum-option-label">Indian Equities</span>
                </Link>

                <Link href="/workspace" className="plum-option-card">
                  <svg width="46" height="46" viewBox="0 0 48 48" fill="none" aria-hidden="true">
                    <rect x="9" y="12" width="30" height="24" rx="4" fill="#F5F0FA" stroke="#111827" strokeWidth="1.6" />
                    <rect x="14" y="18" width="8" height="12" rx="1.5" fill="#542583" fillOpacity="0.35" stroke="#111827" strokeWidth="1.4" />
                    <rect x="26" y="16" width="8" height="14" rx="1.5" fill="#7C3AED" fillOpacity="0.35" stroke="#111827" strokeWidth="1.4" />
                  </svg>
                  <span className="plum-option-label">ETFs &amp; Index</span>
                </Link>

                <Link href="/workspace" className="plum-option-card">
                  <svg width="46" height="46" viewBox="0 0 48 48" fill="none" aria-hidden="true">
                    <path d="M12 31l6-12h12l6 12H12z" fill="#FEF3C7" stroke="#111827" strokeWidth="1.6" strokeLinejoin="round" />
                    <path d="M18 19l3 12M30 19l-3 12" stroke="#D97706" strokeWidth="1.5" />
                  </svg>
                  <span className="plum-option-label">Gold &amp; Silver</span>
                </Link>

                <Link href="/research" className="plum-option-card">
                  <svg width="46" height="46" viewBox="0 0 48 48" fill="none" aria-hidden="true">
                    <path d="M24 9l14 8v14l-14 8-14-8V17l14-8z" fill="#ECFEFF" stroke="#111827" strokeWidth="1.6" strokeLinejoin="round" />
                    <path d="M24 25V9M24 25l14-8M24 25l-14-8" stroke="#0891B2" strokeWidth="1.5" />
                  </svg>
                  <span className="plum-option-label">Whole-Unit Sizing</span>
                </Link>

                <Link href="/research" className="plum-option-card">
                  <svg width="46" height="46" viewBox="0 0 48 48" fill="none" aria-hidden="true">
                    <circle cx="24" cy="24" r="14" fill="#FEF9C3" stroke="#111827" strokeWidth="1.6" />
                    <path d="M19 19h10M19 24h8M22 24c3 0 5 2 5 5l-6 5" stroke="#111827" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  <span className="plum-option-label">INR Budget Math</span>
                </Link>

                <Link href="/history" className="plum-option-card">
                  <svg width="46" height="46" viewBox="0 0 48 48" fill="none" aria-hidden="true">
                    <rect x="11" y="10" width="26" height="28" rx="4" fill="#F3F4F6" stroke="#111827" strokeWidth="1.6" />
                    <path d="M17 19h14M17 25h14M17 31h9" stroke="#542583" strokeWidth="1.8" strokeLinecap="round" />
                  </svg>
                  <span className="plum-option-label">Evidence &amp; Citations</span>
                </Link>

                <Link href="/portfolio" className="plum-option-card">
                  <svg width="46" height="46" viewBox="0 0 48 48" fill="none" aria-hidden="true">
                    <path d="M12 20l12-8 12 8v16H12V20z" fill="#E0F2FE" stroke="#111827" strokeWidth="1.6" strokeLinejoin="round" />
                    <path d="M18 36V25h12v11" stroke="#0284C7" strokeWidth="1.6" />
                  </svg>
                  <span className="plum-option-label">Manual Ledger</span>
                </Link>
              </div>
            </div>
          </section>

          {/* 1c. Three-Column Guardrails Band */}
          <section className="guardrails-band" aria-label="Research guardrails">
            <div className="guardrails-inner">
              <div className="plum-options-head">
                <h2 className="landing-h2" style={{ margin: 0 }}>
                  Three Guardrails. Zero Guesswork.
                </h2>
                <Link href="/workspace" className="btn-landing-violet">
                  Open Dashboard
                  <IconArrowRight width={15} height={15} />
                </Link>
              </div>

              <div className="guardrails-3col">
                <div className="guardrail-col">
                  <svg width="36" height="36" viewBox="0 0 36 36" fill="none" aria-hidden="true">
                    <circle cx="18" cy="18" r="14" fill="#F5F0FA" stroke="#542583" strokeWidth="1.6" />
                    <path d="M18 11v7l4 3" stroke="#542583" strokeWidth="1.8" strokeLinecap="round" />
                  </svg>
                  <h3>Freshness &amp; Point-in-Time</h3>
                  <p>
                    Every quote and NAV carries an observation timestamp. Stale or missing feeds are
                    flagged explicitly rather than silently interpolated.
                  </p>
                </div>

                <div className="guardrail-col">
                  <svg width="36" height="36" viewBox="0 0 36 36" fill="none" aria-hidden="true">
                    <rect x="6" y="7" width="24" height="22" rx="4" fill="#ECFEFF" stroke="#0891B2" strokeWidth="1.6" />
                    <path d="M12 18l4 4 8-8" stroke="#0891B2" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  <h3>Data Rights &amp; Custody</h3>
                  <p>
                    Private portfolio marks and API credentials stay on your local machine. Model
                    calls enforce source usage rights before every step.
                  </p>
                </div>

                <div className="guardrail-col">
                  <svg width="36" height="36" viewBox="0 0 36 36" fill="none" aria-hidden="true">
                    <path d="M8 26l7-7 5 4 8-10" stroke="#059669" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                    <rect x="5" y="5" width="26" height="26" rx="5" stroke="#111827" strokeWidth="1.4" strokeOpacity="0.2" />
                  </svg>
                  <h3>Whole-Unit INR Sizing</h3>
                  <p>
                    Compute feasible whole shares, fee allowances, and residual cash for your exact
                    capital—never fractional-share illusions.
                  </p>
                </div>
              </div>
            </div>
          </section>

          {/* 1d. Research Principles 3-Card Showcase */}
          <section className="principles-band" aria-label="Research principles">
            <div className="principles-inner">
              <div className="principles-head">
                <h2 className="landing-h2" style={{ margin: 0 }}>
                  Built for Clarity &amp; Discipline
                </h2>
                <p className="text-muted" style={{ margin: 0, fontSize: 14.5 }}>
                  Evidence-backed Indian investment research without brokerage clutter
                </p>
              </div>

              <div className="principles-grid">
                <article className="principle-card">
                  <div className="principle-quote-mark" aria-hidden="true">&ldquo;</div>
                  <p className="principle-body">
                    Observed market facts, calculated INR allocations, and model commentary are
                    strictly separated—so every claim traces back to a dated artifact.
                  </p>
                  <div className="principle-foot">Evidence-First Verification</div>
                </article>

                <article className="principle-card">
                  <div className="principle-quote-mark" aria-hidden="true">&ldquo;</div>
                  <p className="principle-body">
                    Excluded and data-limited instruments keep explicit disposition codes instead of
                    disappearing, making near-misses and budget constraints transparent.
                  </p>
                  <div className="principle-foot">Deterministic Screening</div>
                </article>

                <article className="principle-card">
                  <div className="principle-quote-mark" aria-hidden="true">&ldquo;</div>
                  <p className="principle-body">
                    Your external broker remains the only place orders are executed. Outvis
                    tracks manual fills, cost basis, and dated marks in a private ledger.
                  </p>
                  <div className="principle-foot">Read-Only Execution Boundary</div>
                </article>
              </div>
            </div>
          </section>

          {/* 2. Market Discovery & Screener Showcase (TradingView-inspired) */}
          <section id="markets" className="landing-band" aria-labelledby="markets-heading">
            <div className="landing-section">
              <div className="story-section-head">
                <div>
                  <SplitTextReveal
                    as="h2"
                    className="landing-h2"
                    text="Screen Indian instruments with explicit freshness and lot feasibility."
                    staggerMs={32}
                  />
                  <BlurTextReveal
                    as="p"
                    className="text-muted story-section-sub"
                    text="Switch asset classes to preview how Outvis pairs tabular market screening with an inline instrument inspector—without brokerage clutter."
                    staggerMs={18}
                  />
                </div>
                <span className="story-preview-badge">Illustrative Screener Preview</span>
              </div>

              <div className="screener-showcase">
                <div className="screener-main-panel">
                  <div className="screener-toolbar">
                    <div className="screener-tabs" role="tablist" aria-label="Asset classes">
                      {CATEGORY_TABS.map((tab) => {
                        const selected = tab.id === activeCategory;
                        return (
                          <button
                            key={tab.id}
                            type="button"
                            role="tab"
                            aria-selected={selected}
                            className={`screener-tab ${selected ? "is-active" : ""}`}
                            onClick={() => handleCategoryChange(tab.id)}
                          >
                            {tab.label}
                          </button>
                        );
                      })}
                    </div>
                    <Link href="/workspace" className="screener-open-link">
                      Open full screener
                      <IconArrowUpRight width={14} height={14} />
                    </Link>
                  </div>

                  <div className="screener-table-wrap">
                    <table className="screener-table">
                      <thead>
                        <tr>
                          <th>Instrument</th>
                          <th>Venue</th>
                          <th className="num">Price / NAV</th>
                          <th className="num">1D</th>
                          <th>Freshness</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {instruments.map((item) => {
                          const isSelected = item.symbol === activeInstrument.symbol;
                          return (
                            <tr
                              key={item.symbol}
                              className={isSelected ? "is-selected" : ""}
                              onClick={() => setSelectedSymbol(item.symbol)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter" || e.key === " ") {
                                  e.preventDefault();
                                  setSelectedSymbol(item.symbol);
                                }
                              }}
                              tabIndex={0}
                              aria-selected={isSelected}
                            >
                              <td>
                                <div className="screener-symbol-cell">
                                  <strong>{item.symbol}</strong>
                                  <span>{item.name}</span>
                                </div>
                              </td>
                              <td className="text-muted">{item.venue}</td>
                              <td className="num tabular">{item.price}</td>
                              <td className="num tabular">
                                <span
                                  className={`delta-pill ${item.positive ? "is-up" : "is-down"}`}
                                >
                                  {item.positive ? "▲" : "▼"} {item.change}
                                </span>
                              </td>
                              <td>
                                <span className="freshness-tag">{item.freshness}</span>
                              </td>
                              <td>
                                <span
                                  className={`disposition-tag ${
                                    item.disposition === "Eligible" ? "is-eligible" : "is-watch"
                                  }`}
                                >
                                  {item.disposition}
                                </span>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>

                <aside className="screener-inspector" aria-label="Selected instrument inspector">
                  <div className="inspector-head">
                    <div>
                      <div className="inspector-symbol">{activeInstrument.symbol}</div>
                      <div className="inspector-name">{activeInstrument.name}</div>
                    </div>
                    <span className="freshness-tag">{activeInstrument.horizon}</span>
                  </div>

                  <div className="inspector-price-row">
                    <span className="inspector-price tabular">{activeInstrument.price}</span>
                    <span
                      className={`delta-pill ${activeInstrument.positive ? "is-up" : "is-down"}`}
                    >
                      {activeInstrument.positive ? "▲" : "▼"} {activeInstrument.change}
                    </span>
                  </div>

                  <div className="inspector-chart-box">
                    <AnimeSvgChartDraw />
                  </div>

                  <p className="inspector-note">{activeInstrument.note}</p>

                  <div className="inspector-meta-grid">
                    <div>
                      <span>Venue</span>
                      <strong>{activeInstrument.venue}</strong>
                    </div>
                    <div>
                      <span>Freshness</span>
                      <strong>{activeInstrument.freshness}</strong>
                    </div>
                  </div>

                  <Link href="/workspace" className="btn-landing-violet" style={{ width: "100%" }}>
                    Inspect in Market Workspace
                    <IconArrowRight width={15} height={15} />
                  </Link>
                </aside>
              </div>
            </div>
          </section>

          {/* 3. Research & Portfolio Architecture Bento (Shadcn-Fintech inspired) */}
          <section id="platform" className="landing-section" aria-labelledby="platform-heading">
            <div style={{ maxWidth: 680 }}>
              <SplitTextReveal
                as="h2"
                className="landing-h2"
                text="One calm workstation from cited AI research to manual ledger."
                staggerMs={34}
              />
              <BlurTextReveal
                as="p"
                className="text-muted story-section-sub"
                text="Every answer separates observed market facts from deterministic INR sizing, while keeping your actual broker fills in a private ledger."
                staggerMs={18}
              />
            </div>

            <div className="story-bento-grid">
              {/* Left large panel: Evidence-Backed AI Copilot */}
              <article className="bento-panel bento-panel-wide">
                <div className="bento-panel-header">
                  <div className="landing-feature-icon" aria-hidden="true">
                    <IconMessage width={19} height={19} />
                  </div>
                  <div>
                    <h3 className="landing-h3">Evidence-Backed AI Copilot</h3>
                    <p className="text-muted bento-panel-desc">
                      Ask a quick question or launch a structured INR allocation scan. Claims link
                      directly to observation timestamps and coverage status.
                    </p>
                  </div>
                </div>

                <div className="chat-preview-card">
                  <div className="chat-preview-user">
                    <span>Allocate ₹50,000 across Nifty 50 ETFs and Gold for 24 months</span>
                  </div>
                  <div className="chat-preview-assistant">
                    <div className="chat-evidence-row">
                      <span className="evidence-chip is-observed">Observed · NSE EOD</span>
                      <span className="evidence-chip is-calc">Calculated · Whole-Unit</span>
                      <span className="evidence-chip is-rights">Rights · Local Only</span>
                    </div>
                    <p>
                      Screened 18 eligible instruments. Proposed 3 whole-unit sleeves with ₹49,412
                      allocated, ₹118 fee allowance, and ₹470 residual INR cash.
                    </p>
                  </div>
                </div>

                <div className="bento-panel-footer">
                  <Link href="/research" className="btn-landing-outline">
                    Open AI Research Copilot
                    <IconArrowRight width={14} height={14} />
                  </Link>
                </div>
              </article>

              {/* Top right panel: Whole-Unit INR Sizing */}
              <article className="bento-panel">
                <div className="bento-panel-header">
                  <div className="landing-feature-icon" aria-hidden="true">
                    <IconChart width={19} height={19} />
                  </div>
                  <div>
                    <h3 className="landing-h3">Whole-Unit INR Sizing</h3>
                    <p className="text-muted bento-panel-desc">
                      No fractional-share illusions. Every scan computes exact share counts, fee
                      buffers, and residual cash.
                    </p>
                  </div>
                </div>

                <div className="sizing-preview">
                  <div className="sizing-bar" aria-hidden="true">
                    <span className="sizing-seg-core" style={{ width: "68%" }} />
                    <span className="sizing-seg-hedge" style={{ width: "26%" }} />
                    <span className="sizing-seg-cash" style={{ width: "6%" }} />
                  </div>
                  <div className="sizing-legend tabular">
                    <div>
                      <span>Core Equity / ETF</span>
                      <strong>₹34,120</strong>
                    </div>
                    <div>
                      <span>Gold Hedge Sleeve</span>
                      <strong>₹15,292</strong>
                    </div>
                    <div>
                      <span>Residual Cash</span>
                      <strong>₹588</strong>
                    </div>
                  </div>
                </div>
              </article>

              {/* Bottom right panel: Manual Portfolio Ledger */}
              <article className="bento-panel">
                <div className="bento-panel-header">
                  <div className="landing-feature-icon" aria-hidden="true">
                    <IconBriefcase width={19} height={19} />
                  </div>
                  <div>
                    <h3 className="landing-h3">Manual Portfolio Ledger</h3>
                    <p className="text-muted bento-panel-desc">
                      Record actual fills executed on your external broker. Track cost basis,
                      dated marks, and realized P&amp;L separately from research.
                    </p>
                  </div>
                </div>

                <div className="ledger-boundary-list">
                  <div>
                    <IconCheck width={15} height={15} />
                    <span>FIFO / average cost basis &amp; dated mark snapshots</span>
                  </div>
                  <div>
                    <IconShield width={15} height={15} />
                    <span>Zero brokerage orders or fund transfers</span>
                  </div>
                </div>

                <div className="bento-panel-footer">
                  <Link href="/portfolio" className="btn-landing-outline">
                    Open Portfolio Ledger
                    <IconArrowRight width={14} height={14} />
                  </Link>
                </div>
              </article>
            </div>
          </section>

          {/* 4. Four-Stage Verification Workflow */}
          <section id="workflow" className="landing-band" aria-labelledby="workflow-heading">
            <div className="landing-section">
              <div style={{ maxWidth: 680, marginBottom: 32 }}>
                <SplitTextReveal
                  as="h2"
                  className="landing-h2"
                  text="From market discovery to verified allocation."
                  staggerMs={36}
                />
                <BlurTextReveal
                  as="p"
                  className="text-muted story-section-sub"
                  text="Hover or focus any stage to inspect the audit proof and data-rights boundary behind each run."
                  staggerMs={18}
                />
              </div>

              <div className="workflow-grid">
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
            </div>
          </section>

          {/* 5. Final Conversion Band */}
          <section className="landing-section story-cta-band">
            <div className="story-cta-box">
              <div>
                <h2 className="landing-h2">Ready to inspect your next INR allocation?</h2>
                <p className="text-muted story-section-sub" style={{ marginBottom: 0 }}>
                  Explore Indian equities, ETFs, and funds or start a cited research session with
                  full local data custody.
                </p>
              </div>
              <div className="hero-cta-row">
                <Link href="/workspace" className="btn-landing-violet btn-landing-lg">
                  Open Market Dashboard
                  <IconArrowRight width={16} height={16} />
                </Link>
                <Link href="/research" className="btn-landing-outline">
                  Start AI Research
                </Link>
              </div>
            </div>
          </section>
        </main>

        {/* 6. Structured Multi-Column Footer */}
        <footer className="landing-footer">
          <div className="landing-footer-grid">
            <div className="footer-brand-col">
              <Link href="/" className="landing-brand footer-brand-lockup" aria-label={`${OUTVIS_BRAND.name} — ${OUTVIS_BRAND.tagline}`}>
                <OutvisWordmark height={26} className="landing-brand-wordmark" />
              </Link>
              <span className="footer-tagline-badge">{OUTVIS_BRAND.tagline}</span>
              <p className="footer-brand-copy">
                Private Indian investment research workspace for shares, ETFs, mutual funds, and
                commodity vehicles. Built for clarity, deterministic INR math, and local custody.
              </p>
              <span className="footer-status-pill">
                <IconShield width={13} height={13} />
                Read-Only Decision Support
              </span>
            </div>

            <div className="footer-col">
              <h3>Workspace</h3>
              <ul>
                <li>
                  <Link href="/workspace">Market Dashboard</Link>
                </li>
                <li>
                  <Link href="/research">AI Research Copilot</Link>
                </li>
                <li>
                  <Link href="/portfolio">Manual Portfolio</Link>
                </li>
                <li>
                  <Link href="/history">Run History</Link>
                </li>
              </ul>
            </div>

            <div className="footer-col">
              <h3>Platform</h3>
              <ul>
                <li>
                  <a href="#markets">Market Screener</a>
                </li>
                <li>
                  <a href="#platform">Architecture</a>
                </li>
                <li>
                  <a href="#workflow">4-Stage Workflow</a>
                </li>
                <li>
                  <Link href="/settings">Settings &amp; Methodology</Link>
                </li>
              </ul>
            </div>

            <div className="footer-col">
              <h3>Guardrails</h3>
              <ul className="footer-guardrails">
                <li>No brokerage order execution</li>
                <li>Explicit quote freshness &amp; lag labels</li>
                <li>Whole-unit INR sizing &amp; cash tracking</li>
                <li>Local-first data &amp; credential custody</li>
              </ul>
            </div>
          </div>

          <div className="landing-footer-bottom">
            <span>
              {OUTVIS_BRAND.name} · {OUTVIS_BRAND.tagline} · Private Indian Investment Research — Informational decision support only,
              not investment advice or a brokerage service.
            </span>
            <a href="#top" className="landing-nav-link">
              Back to top ↑
            </a>
          </div>
        </footer>
      </div>
    </ClickSparkLayer>
  );
}
