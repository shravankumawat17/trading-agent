"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import type { AssetType, PortfolioValuation } from "@/api/client-wrapper/types";
import { Badge } from "@/components/ui/Badge";
import {
  IconArrowRight,
  IconArrowUpRight,
  IconBriefcase,
  IconChart,
  IconChevronRight,
  IconPlus,
  IconSearch,
  IconSettings,
} from "@/components/ui/Icons";
import { demoAdapter } from "@/lib/demo-adapter";
import { DEMO_RUN_ID, DEMO_SESSION_ID } from "@/lib/demo-fixtures";
import { ASSET_TYPE_LABELS, formatInr, formatTimestamp } from "@/lib/format";
import { useInstrumentsState } from "@/lib/use-instruments";
import { useWorkspace } from "@/lib/workspace-context";

const PAGE_SIZE = 50;

export default function WorkspaceOverviewPage() {
  const { mode, health, sessions } = useWorkspace();
  const { items: instruments, loading: instrumentsLoading, error: instrumentsError } = useInstrumentsState();
  const [valuation, setValuation] = useState<PortfolioValuation | null>(null);
  const [portfolioError, setPortfolioError] = useState<string | null>(null);
  const [familyFilter, setFamilyFilter] = useState<"all" | AssetType>("all");
  const [exchangeFilter, setExchangeFilter] = useState<"all" | "NSE" | "BSE">("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [page, setPage] = useState(1);
  const [entryCount, setEntryCount] = useState<number>(0);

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

  const filteredAll = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return instruments.filter((i) => {
      if (familyFilter !== "all" && i.asset_type !== familyFilter) return false;
      if (exchangeFilter !== "all" && !i.instrument_id.includes(`:${exchangeFilter}:`)) return false;
      if (q && !i.instrument_id.toLowerCase().includes(q) && !(i.name ?? "").toLowerCase().includes(q)) return false;
      return true;
    });
  }, [exchangeFilter, familyFilter, instruments, searchQuery]);

  const totalPages = Math.max(1, Math.ceil(filteredAll.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);
  const startIdx = (currentPage - 1) * PAGE_SIZE;
  const filtered = useMemo(
    () => filteredAll.slice(startIdx, startIdx + PAGE_SIZE),
    [filteredAll, startIdx],
  );

  const isPg = mode === "live" && health?.persistence === "postgresql";
  const hasGoldenSeed = mode === "demo" || sessions.some((s) => s.id === DEMO_SESSION_ID);
  const isUpstox = health?.data_provider === "upstox";
  const explorerHref =
    mode === "demo" ? "/assets/EQ-A" : filtered[0] ? `/assets/${encodeURIComponent(filtered[0].instrument_id)}` : "/workspace";
  const pnlNum = valuation ? Number(valuation.unrealized_pnl_inr) : 0;

  return (
    <div className="stack-lg">
      <div className="page-header">
        <div className="page-header-copy">
          <h1>Research Overview</h1>
          <p className="small muted">
            {isPg
              ? `PostgreSQL · DATA_PROVIDER=${health?.data_provider ?? "synthetic"} · MODEL_PROVIDER=${health?.model_provider ?? "fake"}${isUpstox ? ` · Upstox: ${health?.upstox_status ?? "unknown"}` : ""}.`
              : mode === "live"
                ? "Live API mode selected — check backend connection status in Settings."
                : "Operating on deterministic synthetic G0 fixtures. No live quotes or brokerage orders."}
          </p>
        </div>
        <div className="page-actions">
          {hasGoldenSeed && (
            <Link href={`/sessions/${DEMO_SESSION_ID}/runs/${DEMO_RUN_ID}`} className="btn btn-sm">
              <IconChart size={14} />
              <span>Golden Report</span>
            </Link>
          )}
          <Link href="/portfolio" className="btn btn-sm">
            <IconBriefcase size={14} />
            <span>Portfolio</span>
          </Link>
          <Link href="/research" className="btn btn-sm btn-primary">
            <IconPlus size={14} />
            <span>New Research</span>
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
            <div className="tabular" style={{ fontSize: "clamp(30px, 3vw, 40px)", fontWeight: 600, letterSpacing: "-0.035em", lineHeight: 1.08, color: "var(--text-primary)" }}>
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

        <div className="card stack" style={{ justifyContent: "space-between", gap: 18 }}>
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
              <strong className="tabular">{instrumentsLoading ? "Loading…" : instruments.length.toLocaleString("en-IN")}</strong>
            </div>
          </div>

          <div className="row-between" style={{ paddingTop: 10, borderTop: "1px solid var(--border)" }}>
            <Link href="/settings" className="btn btn-sm">
              <IconSettings size={14} />
              <span>Data &amp; Upstox</span>
            </Link>
            <Link href="/research" className="btn btn-sm btn-primary">
              <span>Start Session</span>
              <IconArrowRight size={14} />
            </Link>
          </div>
        </div>
      </section>

      {/* Instrument Universe Table */}
      <section className="card stack" aria-labelledby="universe-heading">
        <div className="row-between">
          <div>
            <h2 id="universe-heading">Research Universe</h2>
            <p className="small muted">
              {isUpstox
                ? `Showing ${filteredAll.length === 0 ? 0 : startIdx + 1}–${Math.min(startIdx + PAGE_SIZE, filteredAll.length)} of ${filteredAll.length.toLocaleString("en-IN")} Upstox cash-market identities. Browse every page or search by name/ISIN.`
                : "Select an instrument to view OHLC candlesticks, mutual fund NAV curves, metrics, and provenance."}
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
                placeholder="Search ID, ISIN, or name…"
                aria-label="Search instruments"
                style={{ paddingLeft: 30, width: 220, minHeight: 32 }}
              />
            </div>
            {filtered.length > 0 && (
              <Link href={explorerHref} className="small" style={{ fontWeight: 600, display: "inline-flex", alignItems: "center", gap: 4 }}>
                <span>Open Explorer</span>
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
                ["all", `All (${instruments.length.toLocaleString("en-IN")})`],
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

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Instrument</th>
                <th>Asset Family</th>
                <th>Status</th>
                <th className="num">Quote / NAV</th>
                <th className="num">Action</th>
              </tr>
            </thead>
            <tbody>
              {instrumentsLoading ? (
                <tr>
                  <td colSpan={5} className="muted" style={{ textAlign: "center", padding: 22 }}>
                    Loading instrument catalog…
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={5} className="muted" style={{ textAlign: "center", padding: 22 }}>
                    No instruments match the current filter or search.
                  </td>
                </tr>
              ) : (
                filtered.map((inst) => (
                  <tr key={inst.instrument_id}>
                    <td>
                      <Link
                        href={`/assets/${encodeURIComponent(inst.instrument_id)}`}
                        style={{ fontWeight: 600, color: "var(--text-primary)" }}
                      >
                        {inst.instrument_id}
                      </Link>
                      {inst.name && inst.name !== inst.instrument_id && (
                        <div className="small muted">{inst.name}</div>
                      )}
                    </td>
                    <td className="small muted">{ASSET_TYPE_LABELS[inst.asset_type]}</td>
                    <td>
                      <Badge
                        label={
                          inst.status === "missing"
                            ? "Quote on demand"
                            : inst.status === "stale"
                              ? "Stale"
                              : inst.active
                                ? "Active"
                                : "Inactive"
                        }
                        tone={
                          inst.status === "missing"
                            ? "neutral"
                            : inst.status === "stale"
                              ? "warning"
                              : inst.active
                                ? "positive"
                                : "negative"
                        }
                      />
                    </td>
                    <td className="num tabular" style={{ fontWeight: 600 }}>
                      {inst.latest_price_inr ? formatInr(inst.latest_price_inr) : "—"}
                    </td>
                    <td className="num">
                      <Link
                        href={`/assets/${encodeURIComponent(inst.instrument_id)}`}
                        className="btn btn-sm"
                      >
                        Inspect
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {totalPages > 1 && (
          <div className="row-between" style={{ paddingTop: 4 }}>
            <span className="small muted tabular">
              Page {currentPage.toLocaleString("en-IN")} of {totalPages.toLocaleString("en-IN")} ({filteredAll.length.toLocaleString("en-IN")} instruments)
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
