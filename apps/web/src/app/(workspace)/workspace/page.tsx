"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import type { AssetType, PortfolioValuation } from "@/api/client-wrapper/types";
import { Badge } from "@/components/ui/Badge";
import { AutoAnimateList } from "@/components/motion/MotionPrimitives";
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
  const { mode, connectionState, health, sessions, sessionsLoading } = useWorkspace();
  const [valuation, setValuation] = useState<PortfolioValuation | null>(null);
  const [portfolioLoading, setPortfolioLoading] = useState(true);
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
    if (mode === "checking") {
      setPortfolioLoading(true);
      return;
    }
    if (mode === "demo") {
      setValuation(demoAdapter.getPortfolioValuation().valuation);
      setEntryCount(demoAdapter.getEntries().length);
      setPortfolioLoading(false);
      return;
    }

    setPortfolioLoading(true);
    (async () => {
      try {
        let pid: string | null = null;
        const pListRes = await fetch("/api/v1/portfolios", { cache: "no-store" });
        if (!pListRes.ok) {
          if (active) {
            setPortfolioError(`Portfolios unavailable (HTTP ${pListRes.status})`);
            setPortfolioLoading(false);
          }
          return;
        }
        const pData = (await pListRes.json()) as { items?: Array<{ id: string }> };
        if (pData.items && pData.items.length > 0) {
          pid = pData.items[0].id;
        } else if (active) {
          setValuation(null);
          setEntryCount(0);
          setPortfolioLoading(false);
          return;
        }
        if (!pid) {
          if (active) setPortfolioLoading(false);
          return;
        }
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
      } finally {
        if (active) setPortfolioLoading(false);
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
          <h1>Indian Market &amp; Research Overview</h1>
          <p className="small muted">
            {connectionState === "checking"
              ? "Checking backend and data provider connection…"
              : connectionState === "connected_live"
                ? `Connected to local PostgreSQL · ${isUpstox ? "Upstox (connected)" : "Local synthetic catalog"}`
                : connectionState === "auth_required"
                  ? `Connected to local PostgreSQL · Upstox authorization required (${health?.upstox_status ?? "check"})`
                  : connectionState === "connected_fixture"
                    ? "Connected to local Fixture API · Synthetic catalog active."
                    : connectionState === "unavailable"
                      ? "Backend API unavailable. Retry connection or switch to Demo mode in Settings."
                      : "Confirmed Demo mode active (synthetic fixtures). Switch to Live API in Settings."}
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

      {/* Live Indian Market Watchlist — FIRST on desktop and mobile so search & results appear in the first viewport */}
      <section className="card stack" aria-labelledby="universe-heading">
        <div className="row-between">
          <div>
            <h2 id="universe-heading">Indian Stock Market Watchlist</h2>
            <p className="small muted">
              {instrumentsLoading
                ? "Loading supported NSE & BSE instruments…"
                : isUpstox
                  ? searchQuery.trim() || exchangeFilter !== "all" || familyFilter !== "all"
                    ? `Showing ${total === 0 ? 0 : startIdx + 1}–${Math.min(startIdx + PAGE_SIZE, total)} of ${total.toLocaleString("en-IN")} matching instruments.`
                    : `Showing ${total === 0 ? 0 : startIdx + 1}–${Math.min(startIdx + PAGE_SIZE, total)} of ${total.toLocaleString("en-IN")} supported NSE & BSE cash equities and ETFs.`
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

        <div className="row-between" style={{ gap: 10, flexWrap: "wrap" }}>
          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
            <div className="filter-pills" role="tablist" aria-label="Filter universe by asset type">
              {(
                [
                  ["all", "All"],
                  ["equity", "Equities"],
                  ["etf", "ETFs"],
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
            <select
              aria-label="More asset categories"
              className="select"
              style={{ width: "auto", minWidth: 138, height: 32, fontSize: 12.5 }}
              value={familyFilter}
              onChange={(e) => {
                setFamilyFilter(e.target.value as "all" | AssetType);
                setPage(1);
              }}
            >
              <option value="all">All categories</option>
              <option value="equity">Indian Equity</option>
              <option value="etf">ETF</option>
              <option value="open_end_fund">Mutual Fund (Demo)</option>
              <option value="commodity_etf">Commodity ETF</option>
              <option value="commodity_fund">Commodity FoF (Demo)</option>
            </select>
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

        <AutoAnimateList className="table-wrap watchlist-desktop-table">
          <table>
            <thead>
              <tr>
                <th>Symbol &amp; Company</th>
                <th>Type</th>
                <th className="num">Price (INR)</th>
                <th className="num">Day Change</th>
                <th>Quote Status</th>
                <th>Observed Time</th>
                <th className="num">Actions</th>
              </tr>
            </thead>
            <tbody>
              {instrumentsLoading ? (
                <tr>
                  <td colSpan={7} className="muted" style={{ textAlign: "center", padding: 24 }}>
                    Fetching Indian market quotes…
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={7} className="muted" style={{ textAlign: "center", padding: 24 }}>
                    <div className="stack" style={{ alignItems: "center", gap: 10 }}>
                      <span>No instruments match the current filter or search.</span>
                      {(searchQuery.trim() || exchangeFilter !== "all" || familyFilter !== "all") && (
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => {
                            setSearchQuery("");
                            setExchangeFilter("all");
                            setFamilyFilter("all");
                            setPage(1);
                          }}
                        >
                          Clear search &amp; filters
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ) : (
                filtered.map((inst) => {
                  const qStatus = inst.quote_status ?? (inst.status === "missing" ? "missing" : inst.status);
                  const statusLabel =
                    mode === "demo"
                      ? inst.status === "stale"
                        ? "Synthetic (Stale)"
                        : "Synthetic"
                      : qStatus === "current" || qStatus === "ok"
                        ? "Current Quote"
                        : qStatus === "stale"
                          ? "Prior / Stale"
                          : "Missing Quote";
                  const statusTone =
                    qStatus === "missing"
                      ? "neutral"
                      : qStatus === "stale"
                        ? "warning"
                        : mode === "demo"
                          ? "info"
                          : "positive";
                  return (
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
                        {inst.change_label && inst.change_label !== "—" ? inst.change_label : "Unavailable"}
                      </td>
                      <td>
                        <Badge label={statusLabel} tone={statusTone} />
                      </td>
                      <td className="small muted tabular">
                        {inst.as_of ? formatTimestamp(inst.as_of) : "—"}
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
                            href={`/research?instrumentId=${encodeURIComponent(inst.instrument_id)}&name=${encodeURIComponent(inst.name || inst.symbol || inst.instrument_id)}&exchange=${encodeURIComponent(inst.instrument_id.split(":")[1] || "")}&prompt=${encodeURIComponent(`Analyze ${inst.name || inst.symbol || inst.instrument_id} (${inst.instrument_id}) with current price, key risks, and suitability.`)}`}
                            className="btn btn-sm"
                          >
                            Ask AI
                          </Link>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </AutoAnimateList>

        {/* Mobile Watchlist Cards: price, status, observed time, and Chart/Ask AI visible without horizontal scroll */}
        <div className="watchlist-mobile-cards">
          {instrumentsLoading ? (
            <div className="banner banner-info" role="status">
              <span>Loading supported Indian stocks…</span>
            </div>
          ) : filtered.length === 0 ? (
            <div className="banner banner-info">
              <span>No instruments match the current filter or search.</span>
              {(searchQuery.trim() || exchangeFilter !== "all" || familyFilter !== "all") && (
                <div>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => {
                      setSearchQuery("");
                      setExchangeFilter("all");
                      setFamilyFilter("all");
                      setPage(1);
                    }}
                  >
                    Clear search &amp; filters
                  </button>
                </div>
              )}
            </div>
          ) : (
            filtered.slice(0, 20).map((inst) => {
              const qStatus = inst.quote_status ?? (inst.status === "missing" ? "missing" : inst.status);
              const statusLabel =
                mode === "demo"
                  ? inst.status === "stale"
                    ? "Synthetic (Stale)"
                    : "Synthetic"
                  : qStatus === "current" || qStatus === "ok"
                    ? "Current Quote"
                    : qStatus === "stale"
                      ? "Prior / Stale"
                      : "Missing Quote";
              const statusTone =
                qStatus === "missing" ? "neutral" : qStatus === "stale" ? "warning" : mode === "demo" ? "info" : "positive";
              return (
                <article key={inst.instrument_id} className="watchlist-mobile-card">
                  <div className="row-between" style={{ alignItems: "flex-start", gap: 8 }}>
                    <div style={{ minWidth: 0 }}>
                      <strong style={{ fontSize: 15, display: "block" }}>{inst.symbol || inst.instrument_id}</strong>
                      <span className="small muted" style={{ display: "block" }}>
                        {inst.name || inst.instrument_id} · {inst.instrument_id.split(":")[1] || ASSET_TYPE_LABELS[inst.asset_type]}
                      </span>
                    </div>
                    <strong className="tabular" style={{ fontSize: 16, whiteSpace: "nowrap" }}>
                      {inst.latest_price_inr ? formatInr(inst.latest_price_inr) : "—"}
                    </strong>
                  </div>
                  <div className="row-between" style={{ gap: 8, flexWrap: "wrap" }}>
                    <Badge label={statusLabel} tone={statusTone} />
                    <span className="small muted tabular">
                      {inst.as_of ? formatTimestamp(inst.as_of) : "Time unavailable"}
                    </span>
                  </div>
                  <div className="row" style={{ gap: 8 }}>
                    <Link href={`/assets/${encodeURIComponent(inst.instrument_id)}`} className="btn btn-sm" style={{ flex: 1 }}>
                      Chart
                    </Link>
                    <Link
                      href={`/research?instrumentId=${encodeURIComponent(inst.instrument_id)}&name=${encodeURIComponent(inst.name || inst.symbol || inst.instrument_id)}&exchange=${encodeURIComponent(inst.instrument_id.split(":")[1] || "")}&prompt=${encodeURIComponent(`Analyze ${inst.name || inst.symbol || inst.instrument_id} (${inst.instrument_id}) with current price, key risks, and suitability.`)}`}
                      className="btn btn-sm btn-primary"
                      style={{ flex: 1 }}
                    >
                      Ask AI
                    </Link>
                  </div>
                </article>
              );
            })
          )}
        </div>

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

      {/* Portfolio Summary & Collapsible Diagnostics (below the primary market watchlist) */}
      <section className="workspace-hero-grid" aria-label="Portfolio and system summary">
        <div className="card card-featured stack" style={{ justifyContent: "space-between", gap: 18 }}>
          <div className="row-between">
            <span style={{ fontSize: 11.5, fontWeight: 600, letterSpacing: "0.06em", textTransform: "uppercase", color: "#ddd6fe" }}>
              Manual Portfolio Ledger
            </span>
            <Badge
              label={
                connectionState === "checking" || portfolioLoading
                  ? "Loading…"
                  : connectionState === "unavailable"
                    ? "Unavailable"
                    : mode === "demo"
                      ? "Demo Sample"
                      : valuation && !valuation.synthetic
                        ? "Live Marks"
                        : entryCount === 0
                          ? "Empty"
                          : "Unavailable"
              }
              tone={
                connectionState === "checking" || portfolioLoading
                  ? "neutral"
                  : valuation && !valuation.synthetic
                    ? "positive"
                    : "neutral"
              }
            />
          </div>

          <div className="stack" style={{ gap: 6 }}>
            <div className="tabular" style={{ fontSize: "clamp(28px, 3vw, 38px)", fontWeight: 600, letterSpacing: "-0.035em", lineHeight: 1.08, color: "#ffffff" }}>
              {connectionState === "checking" || portfolioLoading
                ? "Loading portfolio…"
                : valuation
                  ? formatInr(valuation.market_value_inr)
                  : entryCount === 0 && mode === "live" && !portfolioError
                    ? "No portfolio yet"
                    : "Valuation unavailable"}
            </div>
            <div className="row" style={{ gap: 14 }}>
              {connectionState === "checking" || portfolioLoading ? (
                <span className="small muted">Fetching portfolio summary and latest marks…</span>
              ) : valuation ? (
                <>
                  <span className="small tabular muted">
                    Cost basis: {formatInr(valuation.cost_basis_inr)}
                  </span>
                  <span
                    className="small tabular"
                    style={{
                      fontWeight: 600,
                      color: pnlNum > 0 ? "#34d399" : pnlNum < 0 ? "#fb7185" : "#d4d4d8",
                    }}
                  >
                    {pnlNum > 0 ? "▲ " : pnlNum < 0 ? "▼ " : ""}
                    {formatInr(valuation.unrealized_pnl_inr)} unrealized
                  </span>
                </>
              ) : (
                <span className="small muted">
                  {portfolioError ?? "Create a portfolio to track manual external fills."}
                </span>
              )}
            </div>
          </div>

          <div className="row-between" style={{ paddingTop: 14, borderTop: "1px solid rgba(255,255,255,0.14)" }}>
            <span className="small muted">
              {connectionState === "checking" || portfolioLoading
                ? "Checking recorded entries…"
                : `${entryCount} recorded ${entryCount === 1 ? "entry" : "entries"} · Read-only ledger`}
            </span>
            <Link
              href="/portfolio"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 6,
                color: "#ddd6fe",
                fontSize: 13,
                fontWeight: 600,
                textDecoration: "none",
              }}
            >
              <span>
                {connectionState === "checking" || portfolioLoading
                  ? "Open portfolio"
                  : entryCount === 0 && mode === "live"
                    ? "Create portfolio"
                    : "Inspect ledger"}
              </span>
              <IconArrowRight size={14} />
            </Link>
          </div>
        </div>

        <div className="card stack">
          <div className="row-between">
            <h2>Market &amp; AI Status</h2>
            <Badge
              label={
                connectionState === "checking"
                  ? "Checking…"
                  : connectionState === "connected_live"
                    ? "Connected"
                    : connectionState === "auth_required"
                      ? `Upstox: ${health?.upstox_status ?? "auth required"}`
                      : connectionState === "connected_fixture"
                        ? "Fixture API"
                        : connectionState === "unavailable"
                          ? "Unavailable"
                          : "Demo Mode"
              }
              tone={
                connectionState === "checking"
                  ? "neutral"
                  : connectionState === "connected_live"
                    ? "positive"
                    : connectionState === "auth_required"
                      ? "warning"
                      : connectionState === "connected_fixture"
                        ? "info"
                        : connectionState === "unavailable"
                          ? "negative"
                          : "warning"
              }
            />
          </div>

          <p className="small muted" style={{ margin: 0 }}>
            {connectionState === "checking"
              ? "Checking backend availability, storage, and data provider entitlements…"
              : connectionState === "auth_required"
                ? "Upstox authorization is required or expired. Check provider status in Settings."
                : connectionState === "unavailable"
                  ? "Local backend is unreachable. Start the server or switch to Demo mode in Settings."
                  : isUpstox
                    ? "Quotes and daily history are read from your authorized Upstox connection. Restricted data stays on local inference."
                    : connectionState === "connected_fixture"
                      ? "Connected to local Fixture API (synthetic records). Configure live providers in Settings."
                      : "Operating on confirmed Demo mode (synthetic fixtures). Connect Upstox in Settings for live market quotes."}
          </p>

          <details style={{ fontSize: 12.5 }}>
            <summary style={{ cursor: "pointer", fontWeight: 600, color: "var(--accent)" }}>
              System &amp; Provider Diagnostics
            </summary>
            <div className="stack" style={{ gap: 8, marginTop: 10, paddingTop: 10, borderTop: "1px solid var(--border)" }}>
              <div className="row-between small">
                <span className="muted">Storage</span>
                <strong>{isPg ? "Local PostgreSQL + Worker" : mode === "live" ? "Fixture API" : "Browser State"}</strong>
              </div>
              <div className="row-between small">
                <span className="muted">Market Feed</span>
                <strong className="mono">{isPg || health ? (health?.data_provider ?? "synthetic") : "demo"}</strong>
              </div>
              <div className="row-between small">
                <span className="muted">Configured Model</span>
                <strong className="mono">{isPg || health ? (health?.model_provider ?? "fake") : "demo"}</strong>
              </div>
              <div className="row-between small">
                <span className="muted">Supported Matches</span>
                <strong className="tabular">{instrumentsLoading ? "Loading…" : total.toLocaleString("en-IN")}</strong>
              </div>
            </div>
          </details>

          <div className="row-between" style={{ paddingTop: 10, borderTop: "1px solid var(--border)" }}>
            <Link href="/settings" className="btn btn-sm">
              <IconSettings size={14} />
              <span>Settings</span>
            </Link>
            <Link href="/research" className="btn btn-sm">
              <span>New Research</span>
              <IconArrowRight size={14} />
            </Link>
          </div>
        </div>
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

        {sessionsLoading || connectionState === "checking" ? (
          <div className="banner banner-info" role="status">
            <strong>Loading research sessions…</strong>
            <span>Fetching your saved sessions from the backend.</span>
          </div>
        ) : sessions.length === 0 ? (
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
                    Created {formatTimestamp(s.created_at)}
                  </span>
                </div>
                <div className="row" style={{ flexShrink: 0 }}>
                  <Badge label={isPg ? "Saved" : mode === "live" ? "API" : "Demo"} tone={isPg ? "positive" : mode === "live" ? "info" : "warning"} />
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
