"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import type { AssetType, PortfolioValuation } from "@/api/client-wrapper/types";
import { AutoAnimateList } from "@/components/motion/MotionPrimitives";
import { SideAiPanel } from "@/components/research/SideAiPanel";
import { Badge } from "@/components/ui/Badge";
import {
  IconArrowRight,
  IconArrowUpRight,
  IconBriefcase,
  IconChevronRight,
  IconMessage,
  IconSearch,
  IconSettings,
  IconSparkles,
} from "@/components/ui/Icons";
import { demoAdapter } from "@/lib/demo-adapter";
import { ASSET_TYPE_LABELS, formatInr, formatTimestamp } from "@/lib/format";
import { usePaginatedInstruments } from "@/lib/use-instruments";
import { useWorkspace } from "@/lib/workspace-context";

const PAGE_SIZE = 50;

const MONOGRAM_COLORS = [
  "#542583",
  "#0f766e",
  "#1d4ed8",
  "#b45309",
  "#be123c",
  "#4338ca",
  "#047857",
  "#7c2d12",
];

function getMonogramColor(symbol: string): string {
  let hash = 0;
  for (let i = 0; i < symbol.length; i += 1) {
    hash = (hash * 31 + symbol.charCodeAt(i)) | 0;
  }
  return MONOGRAM_COLORS[Math.abs(hash) % MONOGRAM_COLORS.length];
}

function getMonogramText(symbol: string): string {
  const clean = symbol.replace(/[^A-Za-z0-9]/g, "");
  return (clean.slice(0, 2) || "IN").toUpperCase();
}

const SUBTABS: Array<{ id: "all" | AssetType; label: string }> = [
  { id: "all", label: "All Markets" },
  { id: "equity", label: "Stocks" },
  { id: "etf", label: "ETFs" },
  { id: "open_end_fund", label: "Mutual Funds" },
  { id: "commodity_etf", label: "Commodity ETFs" },
  { id: "commodity_fund", label: "Commodity Funds" },
];

type MoverFilter = "all" | "under500" | "gainers" | "losers";

export default function WorkspaceOverviewPage() {
  const router = useRouter();
  const { mode, connectionState, health, sessions, sessionsLoading } = useWorkspace();
  const [valuation, setValuation] = useState<PortfolioValuation | null>(null);
  const [portfolioLoading, setPortfolioLoading] = useState(true);
  const [portfolioError, setPortfolioError] = useState<string | null>(null);
  const [familyFilter, setFamilyFilter] = useState<"all" | AssetType>("all");
  const [exchangeFilter, setExchangeFilter] = useState<"all" | "NSE" | "BSE">("all");
  const [moverFilter, setMoverFilter] = useState<MoverFilter>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [page, setPage] = useState(1);
  const [entryCount, setEntryCount] = useState<number>(0);
  const [leftRailMode, setLeftRailMode] = useState<"watchlist" | "ai">("watchlist");
  const [heroPrompt, setHeroPrompt] = useState("");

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

  const highlightedInstruments = useMemo(() => {
    const base = filtered.filter((inst) => {
      if (moverFilter === "under500") {
        const price = Number(inst.latest_price_inr);
        return Number.isFinite(price) && price > 0 && price <= 500;
      }
      if (moverFilter === "gainers") return inst.change_dir === "up";
      if (moverFilter === "losers") return inst.change_dir === "down";
      return true;
    });
    return base.slice(0, 8);
  }, [filtered, moverFilter]);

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

  const handleHeroSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = heroPrompt.trim();
    if (!trimmed) {
      router.push("/research");
      return;
    }
    router.push(`/research?mode=ask&prompt=${encodeURIComponent(trimmed)}`);
  };

  return (
    <div className="stack-lg">
      {/* Compact Header */}
      <div className="page-header">
        <div className="page-header-copy">
          <h1>AI Research &amp; Market Workspace</h1>
          <p className="small muted">
            {connectionState === "checking"
              ? "Checking backend and data provider connection…"
              : connectionState === "connected_live"
                ? `${isPg ? "Local PostgreSQL" : "Live Market Feed"} · ${isUpstox ? "Upstox NSE/BSE connected" : "Local catalog"}`
                : connectionState === "auth_required"
                  ? `Upstox authorization required (${health?.upstox_status ?? "check"})`
                  : connectionState === "connected_fixture"
                    ? "Local Fixture API · Synthetic catalog active"
                    : connectionState === "unavailable"
                      ? "Backend API unavailable. Retry or switch to Demo in Settings."
                      : "Demo mode active (synthetic fixtures)."}
          </p>
        </div>
        <div className="page-actions">
          <Link href="/portfolio" className="btn btn-sm">
            <IconBriefcase size={14} />
            <span>Portfolio</span>
          </Link>
          <Link href="/research" className="btn btn-sm btn-primary">
            <IconSparkles size={14} />
            <span>Launch AI Agent</span>
          </Link>
        </div>
      </div>

      {/* Compact AI Research Command Bar */}
      <section className="ai-hero-card" aria-label="AI Research Agent" style={{ padding: "18px 22px", gap: 12 }}>
        <div className="ai-hero-top" style={{ alignItems: "center" }}>
          <div className="stack" style={{ gap: 4 }}>
            <h2 className="ai-hero-title" style={{ fontSize: 18, margin: 0 }}>
              Ask the AI Research Agent
            </h2>
          </div>
          <div className="ai-hero-ctas">
            <Link href="/research?mode=scan" className="btn btn-sm ai-hero-secondary-btn">
              <span>Deep INR Scan</span>
              <IconArrowRight size={14} />
            </Link>
          </div>
        </div>

        <form className="ai-hero-form" onSubmit={handleHeroSubmit}>
          <IconSearch size={16} className="ai-hero-search-icon" />
          <input
            type="text"
            className="ai-hero-input"
            value={heroPrompt}
            onChange={(e) => setHeroPrompt(e.target.value)}
            placeholder="Search or ask: e.g. Analyze Reliance vs TCS, or allocate ₹5,000 for 30 days…"
            aria-label="Ask the AI Research Agent"
          />
          <button type="submit" className="btn btn-primary">
            <IconMessage size={14} />
            <span>Ask Agent</span>
          </button>
        </form>

        <div className="ai-hero-chips">
          {[
            "Allocate ₹5,000 across NSE equities for 30 days",
            "Compare Reliance vs TCS momentum",
            "Screen liquid NSE stocks under ₹500",
          ].map((promptText) => (
            <Link
              key={promptText}
              href={`/research?mode=ask&prompt=${encodeURIComponent(promptText)}`}
              className="ai-hero-chip"
            >
              <IconSparkles size={12} />
              <span>{promptText}</span>
            </Link>
          ))}
        </div>
      </section>

      {/* Split Terminal Layout: Watchlist Rail + Main Discovery Canvas */}
      <div className="terminal-layout">
        {/* Left Watchlist / Side AI Rail */}
        <aside className="watchlist-rail" aria-label={leftRailMode === "ai" ? "AI Screener" : "Instrument watchlist"}>
          <div className="watchlist-rail-head">
            <div className="watchlist-rail-mode-bar">
              <button
                type="button"
                className={`side-ai-toggle-pill ${leftRailMode === "ai" ? "is-active" : ""}`}
                onClick={() => setLeftRailMode("ai")}
                aria-pressed={leftRailMode === "ai"}
              >
                <IconSparkles size={13} />
                <span>AI</span>
              </button>
              <button
                type="button"
                className={`side-ai-toggle-pill ${leftRailMode === "watchlist" ? "is-active" : ""}`}
                onClick={() => setLeftRailMode("watchlist")}
                aria-pressed={leftRailMode === "watchlist"}
              >
                <span>Watchlist</span>
              </button>
              {leftRailMode === "watchlist" && (
                <span className="watchlist-rail-count tabular" style={{ marginLeft: "auto" }}>
                  {instrumentsLoading
                    ? "…"
                    : `${total === 0 ? 0 : startIdx + 1}–${Math.min(startIdx + PAGE_SIZE, total)} / ${total.toLocaleString("en-IN")}`}
                </span>
              )}
            </div>

            {leftRailMode === "watchlist" && (
              <>
                <div style={{ position: "relative" }}>
                  <IconSearch
                    size={13}
                    style={{
                      position: "absolute",
                      left: 10,
                      top: "50%",
                      transform: "translateY(-50%)",
                      color: "var(--text-muted)",
                    }}
                  />
                  <input
                    type="search"
                    className="input"
                    value={searchQuery}
                    onChange={(e) => {
                      setSearchQuery(e.target.value);
                      setPage(1);
                    }}
                    placeholder="Filter symbol, name, ISIN…"
                    aria-label="Filter watchlist instruments"
                    style={{ paddingLeft: 29, minHeight: 32, fontSize: 12.5 }}
                  />
                </div>

                {isUpstox && (
                  <div className="filter-pills-row" style={{ gap: 6 }}>
                    {(["all", "NSE", "BSE"] as const).map((ex) => (
                      <button
                        key={ex}
                        type="button"
                        className={`filter-pill-btn ${exchangeFilter === ex ? "is-active" : ""}`}
                        style={{ padding: "3px 10px", fontSize: 11.5 }}
                        onClick={() => {
                          setExchangeFilter(ex);
                          setPage(1);
                        }}
                      >
                        {ex === "all" ? "All" : ex}
                      </button>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>

          {leftRailMode === "ai" ? (
            <SideAiPanel title="AI Screener" className="side-ai-in-rail" />
          ) : (
            <div className="watchlist-rail-list">
            {instrumentsLoading ? (
              <div className="small muted" style={{ padding: 18, textAlign: "center" }}>
                Loading quotes…
              </div>
            ) : filtered.length === 0 ? (
              <div className="small muted" style={{ padding: 18, textAlign: "center" }}>
                No matching instruments
              </div>
            ) : (
              filtered.map((inst) => {
                const sym = inst.symbol || inst.instrument_id;
                const exchangeTag = inst.instrument_id.split(":")[1] || ASSET_TYPE_LABELS[inst.asset_type];
                return (
                  <Link
                    key={inst.instrument_id}
                    href={`/assets/${encodeURIComponent(inst.instrument_id)}`}
                    className="watchlist-rail-item"
                  >
                    <div className="watchlist-rail-left">
                      <span
                        className="ticker-monogram"
                        style={{ background: getMonogramColor(sym) }}
                        aria-hidden="true"
                      >
                        {getMonogramText(sym)}
                      </span>
                      <div style={{ minWidth: 0 }}>
                        <div className="watchlist-rail-symbol">{sym}</div>
                        <div className="watchlist-rail-sub">{exchangeTag}</div>
                      </div>
                    </div>
                    <div className="watchlist-rail-right tabular">
                      <div className="watchlist-rail-price">
                        {inst.latest_price_inr ? formatInr(inst.latest_price_inr) : "—"}
                      </div>
                      <div
                        className="watchlist-rail-change"
                        style={{
                          color:
                            inst.change_dir === "up"
                              ? "var(--pos-fg)"
                              : inst.change_dir === "down"
                                ? "var(--neg-fg)"
                                : "var(--text-muted)",
                        }}
                      >
                        {inst.change_label && inst.change_label !== "—" ? inst.change_label : "—"}
                      </div>
                    </div>
                  </Link>
                );
              })
            )}
          </div>
          )}
        </aside>

        {/* Main Terminal Canvas */}
        <div className="terminal-main">
          {/* Category Sub-tabs */}
          <div className="subtabs-bar" role="tablist" aria-label="Filter by asset category">
            {SUBTABS.map((tab) => {
              const active = familyFilter === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  className={`subtab-btn ${active ? "is-active" : ""}`}
                  onClick={() => {
                    setFamilyFilter(tab.id);
                    setPage(1);
                  }}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          {/* Highlighted Instruments Strip */}
          <section className="stack" style={{ gap: 10 }} aria-label="Highlighted instruments">
            <div className="row-between" style={{ gap: 10, flexWrap: "wrap" }}>
              <div className="row" style={{ gap: 6 }}>
                <h2 style={{ fontSize: 15, margin: 0 }}>Market Highlights</h2>
                <IconChevronRight size={15} style={{ color: "var(--text-muted)" }} />
              </div>

              <div className="filter-pills-row">
                {(
                  [
                    { id: "all", label: "All" },
                    { id: "under500", label: "Under ₹500" },
                    { id: "gainers", label: "Top Gainers" },
                    { id: "losers", label: "Top Losers" },
                  ] as const
                ).map((pill) => (
                  <button
                    key={pill.id}
                    type="button"
                    className={`filter-pill-btn ${moverFilter === pill.id ? "is-active" : ""}`}
                    onClick={() => setMoverFilter(pill.id)}
                  >
                    {pill.label}
                  </button>
                ))}
              </div>
            </div>

            {instrumentsLoading ? (
              <div className="card small muted" style={{ padding: 18 }}>
                Fetching Indian market quotes…
              </div>
            ) : highlightedInstruments.length === 0 ? (
              <div className="card small muted" style={{ padding: 18 }}>
                No instruments match this highlight filter on the current page.
              </div>
            ) : (
              <div className="mover-cards-grid">
                {highlightedInstruments.map((inst) => {
                  const sym = inst.symbol || inst.instrument_id;
                  const exchangeLabel = inst.instrument_id.split(":")[1] || ASSET_TYPE_LABELS[inst.asset_type];
                  return (
                    <article key={inst.instrument_id} className="mover-card">
                      <div className="row-between" style={{ gap: 8 }}>
                        <span
                          className="ticker-monogram"
                          style={{ background: getMonogramColor(sym) }}
                          aria-hidden="true"
                        >
                          {getMonogramText(sym)}
                        </span>
                        <span className="small muted" style={{ fontSize: 11, fontWeight: 600 }}>
                          {exchangeLabel}
                        </span>
                      </div>

                      <div className="stack" style={{ gap: 2 }}>
                        <Link
                          href={`/assets/${encodeURIComponent(inst.instrument_id)}`}
                          style={{
                            fontSize: 13.5,
                            fontWeight: 700,
                            color: "var(--text-primary)",
                            textDecoration: "none",
                            whiteSpace: "nowrap",
                            overflow: "hidden",
                            textOverflow: "ellipsis",
                          }}
                        >
                          {sym}
                        </Link>
                        {inst.name && inst.name !== sym && (
                          <span
                            className="small muted"
                            style={{
                              fontSize: 11.5,
                              whiteSpace: "nowrap",
                              overflow: "hidden",
                              textOverflow: "ellipsis",
                            }}
                          >
                            {inst.name}
                          </span>
                        )}
                        <div className="tabular" style={{ fontSize: 16, fontWeight: 700, marginTop: 2 }}>
                          {inst.latest_price_inr ? formatInr(inst.latest_price_inr) : "—"}
                        </div>
                        <div
                          className="tabular"
                          style={{
                            fontSize: 11.5,
                            fontWeight: 600,
                            color:
                              inst.change_dir === "up"
                                ? "var(--pos-fg)"
                                : inst.change_dir === "down"
                                  ? "var(--neg-fg)"
                                  : "var(--text-muted)",
                          }}
                        >
                          {inst.change_label && inst.change_label !== "—" ? inst.change_label : "Live quote"}
                        </div>
                      </div>

                      <div className="mover-card-actions">
                        <Link href={`/assets/${encodeURIComponent(inst.instrument_id)}`} className="btn btn-sm">
                          Chart
                        </Link>
                        <Link
                          href={`/research?instrumentId=${encodeURIComponent(inst.instrument_id)}&name=${encodeURIComponent(inst.name || sym)}&exchange=${encodeURIComponent(inst.instrument_id.split(":")[1] || "")}&prompt=${encodeURIComponent(`Analyze ${inst.name || sym} (${inst.instrument_id}) with current price, key risks, and suitability.`)}`}
                          className="btn btn-sm btn-primary"
                        >
                          Ask AI
                        </Link>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>

          {/* Lower 2-Column Grid: Full Table + Portfolio & Sessions */}
          <div className="terminal-lower-grid">
            {/* Market Watchlist Table */}
            <section className="card stack" aria-labelledby="universe-heading">
              <div className="row-between" style={{ gap: 10, flexWrap: "wrap" }}>
                <div>
                  <h2 id="universe-heading">Supported Universe</h2>
                  <p className="small muted">
                    {instrumentsLoading
                      ? "Loading supported instruments…"
                      : `Showing ${total === 0 ? 0 : startIdx + 1}–${Math.min(startIdx + PAGE_SIZE, total)} of ${total.toLocaleString("en-IN")} instruments.`}
                  </p>
                </div>
                {filtered.length > 0 && (
                  <Link href={explorerHref} className="btn btn-sm btn-ghost" style={{ color: "var(--accent)" }}>
                    <span>Chart Explorer</span>
                    <IconArrowUpRight size={14} />
                  </Link>
                )}
              </div>

              {instrumentsError && (
                <div className="banner banner-negative" role="alert">
                  <strong>Instrument catalog unavailable</strong>
                  <span>{instrumentsError}</span>
                </div>
              )}

              <AutoAnimateList className="table-wrap watchlist-desktop-table">
                <table>
                  <thead>
                    <tr>
                      <th>Symbol &amp; Company</th>
                      <th className="num">Price (INR)</th>
                      <th className="num">1D</th>
                      <th>Status</th>
                      <th className="num">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {instrumentsLoading ? (
                      <tr>
                        <td colSpan={5} className="muted" style={{ textAlign: "center", padding: 24 }}>
                          Fetching Indian market quotes…
                        </td>
                      </tr>
                    ) : filtered.length === 0 ? (
                      <tr>
                        <td colSpan={5} className="muted" style={{ textAlign: "center", padding: 24 }}>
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
                              ? "Current"
                              : qStatus === "stale"
                                ? "Stale"
                                : "Missing";
                        const statusTone =
                          qStatus === "missing"
                            ? "neutral"
                            : qStatus === "stale"
                              ? "warning"
                              : mode === "demo"
                                ? "info"
                                : "positive";
                        const sym = inst.symbol || inst.instrument_id;
                        const exchangeTag = inst.instrument_id.split(":")[1] || ASSET_TYPE_LABELS[inst.asset_type];
                        const deltaClass =
                          inst.change_dir === "up"
                            ? "delta-pill delta-up"
                            : inst.change_dir === "down"
                              ? "delta-pill delta-down"
                              : "delta-pill delta-flat";
                        return (
                          <tr key={inst.instrument_id}>
                            <td>
                              <div className="row" style={{ gap: 10, alignItems: "center" }}>
                                <span
                                  className="ticker-monogram"
                                  style={{ background: getMonogramColor(sym) }}
                                  aria-hidden="true"
                                >
                                  {getMonogramText(sym)}
                                </span>
                                <div style={{ minWidth: 0 }}>
                                  <div className="row" style={{ gap: 6, alignItems: "center" }}>
                                    <Link
                                      href={`/assets/${encodeURIComponent(inst.instrument_id)}`}
                                      style={{ fontWeight: 600, color: "var(--text-primary)", textDecoration: "none" }}
                                    >
                                      {sym}
                                    </Link>
                                    <span className="exchange-tag">{exchangeTag}</span>
                                  </div>
                                  <div className="small muted" style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", maxWidth: 260 }}>
                                    {inst.name && inst.name !== inst.symbol ? inst.name : ASSET_TYPE_LABELS[inst.asset_type]}
                                  </div>
                                </div>
                              </div>
                            </td>
                            <td className="num tabular" style={{ fontWeight: 600 }}>
                              {inst.latest_price_inr ? formatInr(inst.latest_price_inr) : "—"}
                            </td>
                            <td className="num tabular">
                              <span className={deltaClass}>
                                {inst.change_label && inst.change_label !== "—"
                                  ? inst.change_dir === "up"
                                    ? `▲ ${inst.change_label}`
                                    : inst.change_dir === "down"
                                      ? `▼ ${inst.change_label}`
                                      : inst.change_label
                                  : "—"}
                              </span>
                            </td>
                            <td>
                              <Badge label={statusLabel} tone={statusTone} />
                            </td>
                            <td className="num">
                              <div className="row" style={{ justifyContent: "flex-end", gap: 6 }}>
                                <Link href={`/assets/${encodeURIComponent(inst.instrument_id)}`} className="btn btn-sm">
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

              {/* Mobile Cards */}
              <div className="watchlist-mobile-cards">
                {instrumentsLoading ? (
                  <div className="banner banner-info" role="status">
                    <span>Loading supported Indian stocks…</span>
                  </div>
                ) : filtered.length === 0 ? (
                  <div className="banner banner-info">
                    <span>No instruments match the current filter or search.</span>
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
                              {inst.name || inst.instrument_id} · {ASSET_TYPE_LABELS[inst.asset_type]}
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
                    Page {currentPage.toLocaleString("en-IN")} of {totalPages.toLocaleString("en-IN")}
                  </span>
                  <div className="row" style={{ gap: 6 }}>
                    <button type="button" className="btn btn-sm" disabled={currentPage <= 1} onClick={() => setPage(1)}>
                      First
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={currentPage <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                    >
                      Prev
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={currentPage >= totalPages}
                      onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    >
                      Next
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={currentPage >= totalPages}
                      onClick={() => setPage(totalPages)}
                    >
                      Last
                    </button>
                  </div>
                </div>
              )}
            </section>

            {/* Right Column: Portfolio Ledger + Recent Sessions + Diagnostics */}
            <div className="stack">
              <div className="card card-featured stack" style={{ justifyContent: "space-between", gap: 16 }}>
                <div className="row-between">
                  <span
                    style={{
                      fontSize: 11.5,
                      fontWeight: 600,
                      letterSpacing: "0.06em",
                      textTransform: "uppercase",
                      color: "#ddd6fe",
                    }}
                  >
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
                              : valuation?.synthetic
                                ? "Synthetic Marks"
                                : entryCount === 0
                                  ? "Empty"
                                  : "Unavailable"
                    }
                    tone={
                      connectionState === "checking" || portfolioLoading
                        ? "neutral"
                        : valuation && !valuation.synthetic
                          ? "positive"
                          : valuation?.synthetic
                            ? "info"
                            : "neutral"
                    }
                  />
                </div>

                <div className="stack" style={{ gap: 6 }}>
                  <div
                    className="tabular"
                    style={{
                      fontSize: "clamp(26px, 2.5vw, 34px)",
                      fontWeight: 600,
                      letterSpacing: "-0.035em",
                      lineHeight: 1.08,
                      color: "#ffffff",
                    }}
                  >
                    {connectionState === "checking" || portfolioLoading
                      ? "Loading portfolio…"
                      : valuation
                        ? formatInr(valuation.market_value_inr)
                        : entryCount === 0 && mode === "live" && !portfolioError
                          ? "No portfolio yet"
                          : "Valuation unavailable"}
                  </div>
                  <div className="row" style={{ gap: 12, flexWrap: "wrap" }}>
                    {connectionState === "checking" || portfolioLoading ? (
                      <span className="small muted">Fetching portfolio summary…</span>
                    ) : valuation ? (
                      <>
                        <span className="small tabular muted">Cost: {formatInr(valuation.cost_basis_inr)}</span>
                        <span
                          className="small tabular"
                          style={{
                            fontWeight: 600,
                            color: pnlNum > 0 ? "#34d399" : pnlNum < 0 ? "#fb7185" : "#d4d4d8",
                          }}
                        >
                          {pnlNum > 0 ? "▲ " : pnlNum < 0 ? "▼ " : ""}
                          {formatInr(valuation.unrealized_pnl_inr)}
                        </span>
                      </>
                    ) : (
                      <span className="small muted">
                        {portfolioError ?? "Create a portfolio to track manual fills."}
                      </span>
                    )}
                  </div>
                </div>

                <div className="row-between" style={{ paddingTop: 12, borderTop: "1px solid rgba(255,255,255,0.14)" }}>
                  <span className="small muted">
                    {entryCount} {entryCount === 1 ? "entry" : "entries"} · Read-only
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
                    <span>{entryCount === 0 && mode === "live" ? "Create" : "Inspect"}</span>
                    <IconArrowRight size={14} />
                  </Link>
                </div>
              </div>

              <section className="card stack" aria-labelledby="recent-sessions-heading">
                <div className="row-between">
                  <h2 id="recent-sessions-heading">Recent Sessions</h2>
                  <Link href="/history" className="btn btn-sm">
                    History
                  </Link>
                </div>

                {sessionsLoading || connectionState === "checking" ? (
                  <p className="small muted">Loading research sessions…</p>
                ) : sessions.length === 0 ? (
                  <p className="small muted">Launch a research request to create your first session.</p>
                ) : (
                  <div className="stack" style={{ gap: 8 }}>
                    {sessions.slice(0, 4).map((s) => (
                      <Link
                        key={s.id}
                        href={`/sessions/${encodeURIComponent(s.id)}`}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "space-between",
                          padding: "10px 12px",
                          borderRadius: "var(--radius-sm)",
                          border: "1px solid var(--border)",
                          background: "var(--bg-elevated)",
                          color: "var(--text-primary)",
                          textDecoration: "none",
                          gap: 10,
                        }}
                      >
                        <div className="stack" style={{ gap: 2, minWidth: 0 }}>
                          <strong style={{ fontSize: 13, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                            {s.title}
                          </strong>
                          <span className="small muted">{formatTimestamp(s.created_at)}</span>
                        </div>
                        <IconChevronRight size={15} style={{ color: "var(--text-muted)", flexShrink: 0 }} />
                      </Link>
                    ))}
                  </div>
                )}

                <details style={{ fontSize: 12, paddingTop: 6, borderTop: "1px solid var(--border)" }}>
                  <summary style={{ cursor: "pointer", fontWeight: 600, color: "var(--accent)" }}>
                    System &amp; Provider Diagnostics
                  </summary>
                  <div className="stack" style={{ gap: 6, marginTop: 8 }}>
                    <div className="row-between small">
                      <span className="muted">Storage</span>
                      <strong>{isPg ? "PostgreSQL" : isUpstox ? "Upstox Live (In-Memory)" : mode === "live" ? "Fixture API" : "Browser State"}</strong>
                    </div>
                    <div className="row-between small">
                      <span className="muted">Market Feed</span>
                      <strong className="mono">{isPg || health ? (health?.data_provider ?? "synthetic") : "demo"}</strong>
                    </div>
                    <div className="row-between small">
                      <span className="muted">Model</span>
                      <strong className="mono">{isPg || health ? (health?.model_provider ?? "fake") : "demo"}</strong>
                    </div>
                    <div className="row-between small">
                      <span className="muted">Settings</span>
                      <Link href="/settings" style={{ color: "var(--accent)", fontWeight: 600 }}>
                        <IconSettings size={12} /> Configure
                      </Link>
                    </div>
                  </div>
                </details>
              </section>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
