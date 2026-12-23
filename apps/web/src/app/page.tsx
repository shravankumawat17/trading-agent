import Link from "next/link";
import { HeroRobot } from "@/components/hero/HeroRobot";
import { IntakeForm } from "@/components/intake/IntakeForm";
import { IconArrowRight, IconShield } from "@/components/ui/Icons";
import { DEMO_RUN_ID, DEMO_SESSION_ID } from "@/lib/demo-fixtures";

export default function HomePage() {
  return (
    <div className="stack-lg">
      <section className="hero-grid" aria-label="Research workspace introduction">
        <div className="stack" style={{ gap: 16 }}>
          <h1 className="hero-headline">
            Private, evidence-first Indian investment research.
          </h1>
          <p className="hero-copy">
            Screen Indian cash equities, ETFs, mutual funds, and commodity funds within your exact INR budget and
            horizon. Inspect hard exclusions, stale-data gaps, allocation math, and source digests without live
            brokerage execution or fabricated predictions.
          </p>
          <div className="row">
            <a href="#intake-card" className="btn btn-primary">
              <span>Start Research</span>
              <IconArrowRight size={15} />
            </a>
            <Link
              href={`/sessions/${DEMO_SESSION_ID}/runs/${DEMO_RUN_ID}`}
              className="btn"
            >
              Open Golden Fixture Report
            </Link>
          </div>
          <div className="row small muted" style={{ gap: 16, paddingTop: 4 }}>
            <span className="row" style={{ gap: 5 }}>
              <IconShield size={14} />
              <span>Local-first · ₹0 paid calls</span>
            </span>
            <span>Read-only · Manual portfolio ledger</span>
          </div>
        </div>

        <HeroRobot />
      </section>

      <section id="intake-card" className="card" aria-labelledby="intake-heading">
        <div className="card-header">
          <div>
            <h2 id="intake-heading">New research request</h2>
            <p className="small muted">
              Configure capital, horizon, asset families, and constraints. All demo runs are explicitly synthetic.
            </p>
          </div>
        </div>
        <IntakeForm />
      </section>

      <section className="grid-3" aria-label="Supported product families">
        <article className="card card-tight stack" style={{ gap: 6 }}>
          <h3>Indian Cash Equities &amp; ETFs</h3>
          <p className="small muted">
            Whole-share affordability checks, OHLC candlestick history with volume, lot sizes, and hard tradability
            filtering.
          </p>
          <div className="row" style={{ marginTop: "auto", paddingTop: 4 }}>
            <Link href="/assets/EQ-A" className="small" style={{ fontWeight: 600 }}>
              Inspect EQ-A →
            </Link>
            <Link href="/assets/ETF-A" className="small" style={{ fontWeight: 600 }}>
              Inspect ETF-A →
            </Link>
          </div>
        </article>

        <article className="card card-tight stack" style={{ gap: 6 }}>
          <h3>Open-Ended Mutual Funds</h3>
          <p className="small muted">
            Dedicated NAV line series (never fabricated OHLC candles), minimum purchase thresholds, and scheme plan
            context.
          </p>
          <div className="row" style={{ marginTop: "auto", paddingTop: 4 }}>
            <Link href="/assets/MF-A" className="small" style={{ fontWeight: 600 }}>
              Inspect MF-A →
            </Link>
          </div>
        </article>

        <article className="card card-tight stack" style={{ gap: 6 }}>
          <h3>Commodity ETFs &amp; FoFs</h3>
          <p className="small muted">
            Distinguishes the investable INR fund/ETF vehicle from the underlying commodity benchmark/spot input.
          </p>
          <div className="row" style={{ marginTop: "auto", paddingTop: 4 }}>
            <Link href="/assets/GOLD-A" className="small" style={{ fontWeight: 600 }}>
              Inspect GOLD-A →
            </Link>
            <Link href="/assets/GOLD-F" className="small" style={{ fontWeight: 600 }}>
              Inspect GOLD-F →
            </Link>
          </div>
        </article>
      </section>
    </div>
  );
}
