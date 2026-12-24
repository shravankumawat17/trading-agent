"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import type { AssetType, PortfolioValuation } from "@/api/client-wrapper/types";
import { Badge } from "@/components/ui/Badge";
import { AutoAnimateList, SplitTextReveal, TiltSpringCard } from "@/components/motion/MotionPrimitives";
import {
  IconArrowRight,
  IconArrowUpRight,
  IconBriefcase,
  IconChevronRight,
  IconMessage,
  IconSearch,
  IconSettings,
} from "@/components/ui/Icons";
import { demoAdapter } from "@/lib/demo-adapter";
import { ASSET_TYPE_LABELS, formatInr, formatTimestamp } from "@/lib/format";
import { usePaginatedInstruments } from "@/lib/use-instruments";
import { useWorkspace } from "@/lib/workspace-context";

const PAGE_SIZE = 50;

export default function WorkspaceOverviewPage() {
  const { mode, health, sessions } = useWorkspace();
  const [valuation, setValuation] = useState<PortfolioValuation | null>(null);
  const [portfolioError, setPortfolioError] = useState<string | null>(null);
  const [familyFilter, setFamilyFilter] = useState<"all" | AssetType>("all");
  const [exchangeFilter, setExchangeFilter] = useState<"all" | "NSE" | "BSE">("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [page, setPage] = useState(1);
  const [entryCount, setEntryCount] = useState<number>(0);

  const {
    items: filtered,
    total,
    page: currentPage,
    totalPages,
    loading: instrumentsLoading,
    error: instrumentsError,
  } = usePaginatedInstruments({
    q: searchQuery,
    exchange: exchangeFilter,
    assetType: familyFilter,
    page,
    pageSize: PAGE_SIZE,
    withQuotes: true,
  });

  useEffect(() => {
    let active = true;
    setPortfolioError(null);
    if (mode === "demo") {
      setValuation(demoAdapter.getPortfolioValuation().valuation);
      setEntryCount(demoAdapter.getEntries().length);
      return;
    }

    (async () => {
      try {
        let pid: string | null = null;
        const pListRes = await fetch("/api/v1/portfolios", { cache: "no-store" });
        if (!pListRes.ok) {
          if (active) setPortfolioError(`Portfolios unavailable (HTTP ${pListRes.status})`);
          return;
        }
        const pData = (await pListRes.json()) as { items?: Array<{ id: string }> };
        if (pData.items && pData.items.length > 0) {
          pid = pData.items[0].id;
        } else if (active) {
          setValuation(null);
          setEntryCount(0);
          return;
        }
        if (!pid) return;
        const client = createApiClient();
        const [sumRes, tlRes] = await Promise.all([
          client.GET("/api/v1/portfolios/{portfolio_id}/summary", {
            params: { path: { portfolio_id: pid } },
          }),
          client.GET("/api/v1/portfolios/{portfolio_id}/timeline", {
            params: { path: { portfolio_id: pid } },
          }),
        ]);
        if (!active) return;
        setEntryCount(tlRes.data?.length ?? 0);
        if (sumRes.data) {
          setValuation(sumRes.data);
        } else {
          setValuation(null);
          setPortfolioError(`Valuation unavailable (HTTP ${sumRes.response.status})`);
        }
      } catch (err) {
        if (active) {
          setValuation(null);
          setEntryCount(0);
          setPortfolioError(err instanceof Error ? err.message : "Portfolio service unreachable");
        }
      }
    })();

    return () => {
      active = false;
    };
  }, [mode]);

  const startIdx = (currentPage - 1) * PAGE_SIZE;

  const isPg = mode === "live" && health?.persistence === "postgresql";
  const isUpstox = health?.data_provider === "upstox";
  const explorerHref =
    mode === "demo"
      ? "/assets/EQ-A"
      : filtered[0]
        ? `/assets/${encodeURIComponent(filtered[0].instrument_id)}`
        : "/assets/eq%3ANSE%3AINE002A01018";
  const pnlNum = valuation ? Number(valuation.unrealized_pnl_inr) : 0;

  return (
    <div className="stack-lg">
      <div className="page-header">
        <div className="page-header-copy">
          <SplitTextReveal as="h1" text="Indian Market & Research Overview" staggerMs={32} immediate />
          <p className="small muted">
            {isPg
              ? `Live PostgreSQL · Data: ${health?.data_provider ?? "synthetic"}${isUpstox ? ` (${health?.upstox_status ?? "checking"})` : ""} · AI: ${health?.model_provider ?? "nvidia"}.`
              : mode === "live"
                ? "Live API mode selected — check backend connection status in Settings."
                : "Offline Demo mode active. Switch to Live API in Settings to query Upstox & Nemotron."}
          </p>
        </div>
        <div className="page-actions">
          <Link href="/portfolio" className="btn btn-sm">
            <IconBriefcase size={14} />
            <span>Portfolio</span>
          </Link>
          <Link href="/research" className="btn btn-sm btn-primary">
            <IconMessage size={14} />
            <span>Ask AI Research</span>
          </Link>
        </div>
      </div>

      {/* Asymmetric Executive Hero Row */}
      <section className="workspace-hero-grid" aria-label="Portfolio and engine snapshot">
        <div className="card card-featured stack" style={{ justifyContent: "space-between", gap: 20 }}>
          <div className="row-between">
            <span style={{ fontSize: 11.5, fontWeight: 600, letterSpacing: "0.06em", textTransform: "uppercase", color: "var(--accent)" }}>
              Manual Portfolio Ledger
            </span>
            <Badge
              label={
                mode === "demo"
                  ? "Synthetic Golden"
                  : valuation && !valuation.synthetic
                    ? "Live Upstox Marks"
                    : isPg
                      ? "PostgreSQL"
                      : "Unavailable"
              }
              tone={valuation && !valuation.synthetic ? "positive" : "warning"}
            />
          </div>

          <div className="stack" style={{ gap: 6 }}>
            <div className="tabular" style={{ fontSize: "clamp(30px, 3vw, 40px)", fontWeight: 600, letterSpacing: "-0.035em", lineHeight: 1.08, color: "#ffffff" }}>
              {valuation ? formatInr(valuation.market_value_inr) : entryCount === 0 && mode === "live" ? "No portfolio yet" : "Valuation unavailable"}
            </div>
            <div className="row" style={{ gap: 14 }}>
              {valuation ? (
                <>
                  <span className="small tabular muted">
                    Cost basis: {formatInr(valuation.cost_basis_inr)}
                  </span>
                  <span
                    className="small tabular"
                    style={{
                      fontWeight: 600,
                      color: pnlNum > 0 ? "var(--pos-fg)" : pnlNum < 0 ? "var(--neg-fg)" : "var(--text-secondary)",
                    }}
                  >
                    {pnlNum > 0 ? "▲ " : pnlNum < 0 ? "▼ " : ""}
                    {formatInr(valuation.unrealized_pnl_inr)} unrealized
                  </span>
                </>
              ) : (
                <span className="small muted">
                  {portfolioError ?? "Create a portfolio and record external fills manually."}
                </span>
              )}
            </div>
          </div>

          <div className="row-between" style={{ paddingTop: 14, borderTop: "1px solid var(--border)" }}>
            <span className="small muted">
              {entryCount} recorded {entryCount === 1 ? "entry" : "entries"} · Read-only ledger
            </span>
            <Link
              href="/portfolio"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 6,
                color: "var(--accent)",
                fontSize: 13,
                fontWeight: 600,
                textDecoration: "none",
              }}
            >
              <span>Inspect ledger</span>
              <IconArrowRight size={14} />
            </Link>
          </div>
        </div>

        <TiltSpringCard className="card stack" maxTilt={3}>
          <div className="row-between">
            <h2>Engine &amp; Data Source</h2>
            <Badge
              label={
                isPg
                  ? isUpstox && health?.upstox_status !== "connected"
                    ? `Upstox: ${health?.upstox_status ?? "check"}`
                    : "Integrated"
                  : mode === "live"
                    ? health
                      ? "Fixture API"
                      : "Disconnected"
                    : "Standalone Demo"
              }
              tone={
                isPg
                  ? isUpstox && health?.upstox_status !== "connected"
                    ? "warning"
                    : "positive"
                  : mode === "live"
                    ? health
                      ? "info"
                      : "negative"
                    : "warning"
              }
            />
          </div>

          <div className="stack" style={{ gap: 10 }}>
            <div className="row-between small" style={{ paddingBottom: 9, borderBottom: "1px solid var(--border)" }}>
              <span className="muted">Persistence</span>
              <strong>{isPg ? "PostgreSQL + Worker" : mode === "live" ? (health ? "Loopback Fixture API" : "Unreachable") : "Browser Local State"}</strong>
            </div>
            <div className="row-between small" style={{ paddingBottom: 9, borderBottom: "1px solid var(--border)" }}>
              <span className="muted">DATA_PROVIDER</span>
              <strong className="mono">{isPg || health ? (health?.data_provider ?? "synthetic") : mode === "demo" ? "synthetic (demo)" : "—"}</strong>
            </div>
            <div className="row-between small" style={{ paddingBottom: 9, borderBottom: "1px solid var(--border)" }}>
              <span className="muted">MODEL_PROVIDER</span>
              <strong className="mono">{isPg || health ? (health?.model_provider ?? "fake") : mode === "demo" ? "fake (demo)" : "—"}</strong>
            </div>
            <div className="row-between small">
              <span className="muted">Catalog Identities</span>
              <strong className="tabular">{instrumentsLoading ? "Loading…" : total.toLocaleString("en-IN")}</strong>
            </div>
          </div>

          <div className="row-between" style={{ paddingTop: 10, borderTop: "1px solid var(--border)" }}>
            <Link href="/settings" className="btn btn-sm">
              <IconSettings size={14} />
              <span>Data &amp; Upstox</span>
            </Link>
            <Link href="/research" className="btn btn-sm btn-primary">
              <span>Ask AI Copilot</span>
              <IconArrowRight size={14} />
            </Link>
          </div>
        </TiltSpringCard>
      </section>

      {/* Live Indian Market Watchlist Table */}
      <section className="card stack" aria-labelledby="universe-heading">
        <div className="row-between">
          <div>
            <h2 id="universe-heading">Indian Stock Market Watchlist</h2>
            <p className="small muted">
              {isUpstox
                ? `Showing ${total === 0 ? 0 : startIdx + 1}–${Math.min(startIdx + PAGE_SIZE, total)} of ${total.toLocaleString("en-IN")} NSE & BSE stocks with live Upstox quotes.`
                : "Select an instrument to inspect OHLC candlesticks, mutual fund NAV curves, metrics, and provenance."}
            </p>
          </div>
          <div className="row" style={{ gap: 10 }}>
            <div style={{ position: "relative" }}>
              <IconSearch
                size={14}
                style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)", color: "var(--text-muted)" }}
              />
              <input
                type="search"
                className="input"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setPage(1);
                }}
                placeholder="Search TCS, RELIANCE, ISIN…"
                aria-label="Search instruments"
                style={{ paddingLeft: 30, width: 240, minHeight: 34 }}
              />
            </div>
            {filtered.length > 0 && (
              <Link href={explorerHref} className="small" style={{ fontWeight: 600, display: "inline-flex", alignItems: "center", gap: 4 }}>
                <span>Open Chart Explorer</span>
                <IconArrowUpRight size={14} />
              </Link>
            )}
          </div>
        </div>

        {instrumentsError && (
          <div className="banner banner-negative" role="alert">
            <strong>Instrument catalog unavailable</strong>
            <span>{instrumentsError}</span>
          </div>
        )}

        <div className="row-between" style={{ gap: 10 }}>
          <div className="filter-pills" role="tablist" aria-label="Filter universe by asset type">
            {(
              [
                ["all", `All (${total.toLocaleString("en-IN")})`],
                ["equity", "Equities"],
                ["etf", "ETFs"],
                ["open_end_fund", "Mutual Funds"],
                ["commodity_etf", "Commodity ETF"],
                ["commodity_fund", "Commodity FoF"],
              ] as Array<["all" | AssetType, string]>
            ).map(([val, label]) => (
              <button
                key={val}
                type="button"
                role="tab"
                aria-selected={familyFilter === val}
                className={`filter-pill ${familyFilter === val ? "active" : ""}`}
                onClick={() => {
                  setFamilyFilter(val);
                  setPage(1);
                }}
              >
                {label}
              </button>
            ))}
          </div>

          {isUpstox && (
            <div className="filter-pills" role="tablist" aria-label="Filter by exchange">
              {(["all", "NSE", "BSE"] as const).map((ex) => (
                <button
                  key={ex}
                  type="button"
                  role="tab"
                  aria-selected={exchangeFilter === ex}
                  className={`filter-pill ${exchangeFilter === ex ? "active" : ""}`}
                  onClick={() => {
                    setExchangeFilter(ex);
                    setPage(1);
                  }}
                >
                  {ex === "all" ? "All Exchanges" : ex}
                </button>
              ))}
            </div>
          )}
        </div>

        <AutoAnimateList className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Symbol &amp; Company</th>
                <th>Type</th>
                <th className="num">Live Price (INR)</th>
                <th className="num">Day Change</th>
                <th>Status</th>
                <th className="num">Actions</th>
              </tr>
            </thead>
            <tbody>
              {instrumentsLoading ? (
                <tr>
                  <td colSpan={6} className="muted" style={{ textAlign: "center", padding: 24 }}>
                    Fetching live Indian market quotes…
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={6} className="muted" style={{ textAlign: "center", padding: 24 }}>
                    No instruments match the current filter or search.
                  </td>
                </tr>
              ) : (
                filtered.map((inst) => (
                  <tr key={inst.instrument_id}>
                    <td>
                      <Link
                        href={`/assets/${encodeURIComponent(inst.instrument_id)}`}
                        style={{ fontWeight: 600, color: "var(--text-primary)", textDecoration: "none" }}
                      >
                        {inst.symbol || inst.instrument_id}
                      </Link>
                      <div className="small muted">
                        {inst.name && inst.name !== inst.symbol ? `${inst.name} · ` : ""}
                        <span className="mono">{inst.instrument_id}</span>
                      </div>
                    </td>
                    <td className="small muted">{ASSET_TYPE_LABELS[inst.asset_type]}</td>
                    <td className="num tabular" style={{ fontWeight: 600 }}>
                      {inst.latest_price_inr ? formatInr(inst.latest_price_inr) : "—"}
                    </td>
                    <td
                      className="num tabular"
                      style={{
                        fontWeight: 600,
                        color:
                          inst.change_dir === "up"
                            ? "var(--pos-fg)"
                            : inst.change_dir === "down"
                              ? "var(--neg-fg)"
                              : "var(--text-muted)",
                      }}
                    >
                      {inst.change_label || "—"}
                    </td>
                    <td>
                      <Badge
                        label={
                          inst.status === "missing"
                            ? "Quote on demand"
                            : inst.status === "stale"
                              ? "Market Closed"
                              : inst.active
                                ? "Live"
                                : "Inactive"
                        }
                        tone={
                          inst.status === "missing"
                            ? "neutral"
                            : inst.status === "stale"
                              ? "info"
                              : inst.active
                                ? "positive"
                                : "negative"
                        }
                      />
                    </td>
                    <td className="num">
                      <div className="row" style={{ justifyContent: "flex-end", gap: 6 }}>
                        <Link
                          href={`/assets/${encodeURIComponent(inst.instrument_id)}`}
                          className="btn btn-sm"
                        >
                          Chart
                        </Link>
                        <Link
                          href={`/research?prompt=${encodeURIComponent(`Analyze ${inst.name || inst.symbol || inst.instrument_id} (${inst.instrument_id}) with current price, key risks, and suitability.`)}`}
                          className="btn btn-sm btn-primary"
                        >
                          Ask AI
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </AutoAnimateList>

        {totalPages > 1 && (
          <div className="row-between" style={{ paddingTop: 4 }}>
            <span className="small muted tabular">
              Page {currentPage.toLocaleString("en-IN")} of {totalPages.toLocaleString("en-IN")} ({total.toLocaleString("en-IN")} instruments)
            </span>
            <div className="row" style={{ gap: 6 }}>
              <button type="button" className="btn btn-sm" disabled={currentPage <= 1} onClick={() => setPage(1)}>
                First
              </button>
              <button type="button" className="btn btn-sm" disabled={currentPage <= 1} onClick={() => setPage((p) => Math.max(1, p - 1))}>
                Previous
              </button>
              <button type="button" className="btn btn-sm" disabled={currentPage >= totalPages} onClick={() => setPage((p) => Math.min(totalPages, p + 1))}>
                Next
              </button>
              <button type="button" className="btn btn-sm" disabled={currentPage >= totalPages} onClick={() => setPage(totalPages)}>
                Last
              </button>
            </div>
          </div>
        )}
      </section>

      {/* Recent Sessions */}
      <section className="card stack" aria-labelledby="recent-sessions-heading">
        <div className="row-between">
          <div>
            <h2 id="recent-sessions-heading">Recent Research Sessions</h2>
            <p className="small muted">Resume conversations or open committed run reports.</p>
          </div>
          <Link href="/history" className="btn btn-sm">
            View all history
          </Link>
        </div>

        {sessions.length === 0 ? (
          <div className="banner banner-info">
            <strong>No sessions recorded yet</strong>
            <span>Launch a new research request to create your first session and run report.</span>
          </div>
        ) : (
          <div className="stack" style={{ gap: 8 }}>
            {sessions.slice(0, 5).map((s) => (
              <Link
                key={s.id}
                href={`/sessions/${encodeURIComponent(s.id)}`}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "13px 16px",
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--border)",
                  background: "var(--bg-elevated)",
                  color: "var(--text-primary)",
                  textDecoration: "none",
                  gap: 14,
                }}
              >
                <div className="stack" style={{ gap: 2, minWidth: 0 }}>
                  <strong style={{ fontSize: 14 }}>{s.title}</strong>
                  <span className="small muted">
                    {formatTimestamp(s.created_at)} · <span className="mono">{s.id}</span>
                  </span>
                </div>
                <div className="row" style={{ flexShrink: 0 }}>
                  <Badge label={isPg ? "PostgreSQL" : mode === "live" ? "API" : "Demo"} tone={isPg ? "positive" : mode === "live" ? "info" : "warning"} />
                  <IconChevronRight size={16} style={{ color: "var(--text-muted)" }} />
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
