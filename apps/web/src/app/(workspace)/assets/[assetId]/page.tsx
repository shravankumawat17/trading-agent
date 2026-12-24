"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { parseApiError } from "@/api/client-wrapper/errors";
import type { AssetSeries, AssetType, CandidateDecision } from "@/api/client-wrapper/types";
import { AssetChart } from "@/components/charts/AssetChart";
import { SideAiPanel } from "@/components/research/SideAiPanel";
import { Badge } from "@/components/ui/Badge";
import { IconSearch, IconSparkles } from "@/components/ui/Icons";
import { demoAdapter } from "@/lib/demo-adapter";
import { DEMO_EVIDENCE } from "@/lib/demo-fixtures";
import {
  ASSET_TYPE_LABELS,
  candidateStatusMeta,
  formatInr,
  formatTimestamp,
  isCommodityAsset,
  isFundAsset,
} from "@/lib/format";
import { useWorkspace } from "@/lib/workspace-context";
import { type PaginatedInstrumentItem, usePaginatedInstruments } from "@/lib/use-instruments";

type TabId = "overview" | "metrics" | "peers";

export default function AssetWorkspacePage() {
  const params = useParams<{ assetId: string }>();
  const searchParams = useSearchParams();
  const assetId = decodeURIComponent(params.assetId);
  const runId = searchParams.get("runId");
  const { mode } = useWorkspace();

  const [series, setSeries] = useState<AssetSeries | null>(null);
  const [seriesLoading, setSeriesLoading] = useState(true);
  const [directMeta, setDirectMeta] = useState<PaginatedInstrumentItem | null>(null);
  const [decision, setDecision] = useState<CandidateDecision | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [sideAiOpen, setSideAiOpen] = useState(true);
  const [universeFilter, setUniverseFilter] = useState<"all" | AssetType>("all");
  const [watchlistQuery, setWatchlistQuery] = useState("");
  const [watchlistPage, setWatchlistPage] = useState(1);
  const WATCHLIST_PAGE_SIZE = 25;

  const {
    items: filteredUniverse,
    total: watchlistTotal,
    page: watchlistCurrentPage,
    totalPages: watchlistTotalPages,
    loading: watchlistLoading,
  } = usePaginatedInstruments({
    q: watchlistQuery,
    assetType: universeFilter,
    page: watchlistPage,
    pageSize: WATCHLIST_PAGE_SIZE,
    withQuotes: true,
  });

  const meta = useMemo(
    () => filteredUniverse.find((i) => i.instrument_id === assetId) ?? directMeta ?? null,
    [assetId, directMeta, filteredUniverse],
  );

  useEffect(() => {
    if (mode !== "live") return;
    if (filteredUniverse.some((i) => i.instrument_id === assetId)) return;
    let active = true;
    fetch(
      `/api/v1/instruments?paginate=1&page=1&page_size=5&with_quotes=1&q=${encodeURIComponent(assetId)}`,
      { cache: "no-store" },
    )
      .then((res) => (res.ok ? res.json() : null))
      .then((body) => {
        if (!active || !body?.items?.length) return;
        const exact = (body.items as PaginatedInstrumentItem[]).find((i) => i.instrument_id === assetId);
        if (exact) setDirectMeta(exact);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [assetId, filteredUniverse, mode]);

  const loadAsset = useCallback(async () => {
    if (mode === "checking") return;
    setError(null);
    setSeriesLoading(true);
    if (mode === "demo") {
      const s = demoAdapter.getSeries(assetId);
      setSeries(s);
      if (runId) {
        const rep = demoAdapter.getReport(runId, 1);
        setDecision(rep?.candidates.find((c) => c.instrument_id === assetId) ?? null);
      } else {
        setDecision(null);
      }
      setSeriesLoading(false);
      return;
    }

    const client = createApiClient();
    try {
      const res = await client.GET("/api/v1/assets/{asset_id}/series", {
        params: { path: { asset_id: assetId } },
      });
      if (!res.data) {
        const parsed = parseApiError(res.error, res.response.status);
        setError(`${parsed.code}: ${parsed.message}`);
        setSeries(null);
        return;
      }
      setSeries(res.data);

      if (runId) {
        const repRes = await client.GET("/api/v1/assets/{asset_id}/reports", {
          params: { path: { asset_id: assetId }, query: { runId } },
        });
        if (repRes.data?.candidates?.length) {
          setDecision(repRes.data.candidates.find((c) => c.instrument_id === assetId) ?? repRes.data.candidates[0]);
        }
      }
    } catch (err) {
      const parsed = parseApiError(err, 0);
      setError(`${parsed.code}: ${parsed.message}`);
      setSeries(null);
    } finally {
      setSeriesLoading(false);
    }
  }, [assetId, mode, runId]);

  useEffect(() => {
    loadAsset();
  }, [loadAsset]);

  const evidence = mode === "demo" ? DEMO_EVIDENCE[`evidence-${assetId}`] : undefined;
  const decisionMeta = decision ? candidateStatusMeta(decision.status) : null;
  const peers = useMemo(
    () =>
      filteredUniverse
        .filter((i) => (!meta || i.asset_type === meta.asset_type) && i.instrument_id !== assetId)
        .slice(0, 12),
    [assetId, meta, filteredUniverse],
  );

  const latestCandle = series?.candles?.length ? series.candles[series.candles.length - 1] : null;
  const latestNav = series?.nav?.length ? series.nav[series.nav.length - 1] : null;
  const displayPrice = meta?.latest_price_inr || latestCandle?.close || latestNav?.nav || "";

  const computedStats = useMemo(() => {
    const candles = series?.candles ?? [];
    if (candles.length > 0) {
      const closes = candles.map((c) => Number(c.close)).filter((n) => Number.isFinite(n) && n > 0);
      const highs = candles.map((c) => Number(c.high)).filter((n) => Number.isFinite(n));
      const lows = candles.map((c) => Number(c.low)).filter((n) => Number.isFinite(n));
      const vols = candles.map((c) => Number(c.volume ?? 0)).filter((n) => Number.isFinite(n) && n >= 0);

      const latestClose = closes[closes.length - 1] ?? 0;
      const firstClose = closes[0] ?? latestClose;
      const monthIdx = Math.max(0, closes.length - 22);
      const monthClose = closes[monthIdx] ?? firstClose;

      const periodReturn = firstClose > 0 ? ((latestClose - firstClose) / firstClose) * 100 : null;
      const monthReturn = monthClose > 0 ? ((latestClose - monthClose) / monthClose) * 100 : null;
      const periodHigh = highs.length ? Math.max(...highs) : null;
      const periodLow = lows.length ? Math.min(...lows) : null;

      let annualizedVol: number | null = null;
      if (closes.length >= 10) {
        const rets: number[] = [];
        for (let i = 1; i < closes.length; i++) {
          if (closes[i - 1] > 0) rets.push((closes[i] - closes[i - 1]) / closes[i - 1]);
        }
        if (rets.length > 2) {
          const mean = rets.reduce((a, b) => a + b, 0) / rets.length;
          const variance = rets.reduce((a, b) => a + (b - mean) ** 2, 0) / (rets.length - 1);
          annualizedVol = Math.sqrt(variance) * Math.sqrt(252) * 100;
        }
      }

      const recentVols = vols.slice(-20);
      const avgVol20 = recentVols.length ? recentVols.reduce((a, b) => a + b, 0) / recentVols.length : null;
      const latestVol = vols.length ? vols[vols.length - 1] : null;
      const sma50Slice = closes.slice(-50);
      const sma50 = sma50Slice.length >= 10 ? sma50Slice.reduce((a, b) => a + b, 0) / sma50Slice.length : null;

      return {
        periodHigh,
        periodLow,
        periodReturn,
        monthReturn,
        annualizedVol,
        avgVol20,
        latestVol,
        sma50,
        latestClose,
        pointsCount: candles.length,
      };
    }

    const navs = series?.nav ?? [];
    if (navs.length > 0) {
      const vals = navs.map((n) => Number(n.nav)).filter((n) => Number.isFinite(n) && n > 0);
      const latest = vals[vals.length - 1] ?? 0;
      const first = vals[0] ?? latest;
      return {
        periodHigh: vals.length ? Math.max(...vals) : null,
        periodLow: vals.length ? Math.min(...vals) : null,
        periodReturn: first > 0 ? ((latest - first) / first) * 100 : null,
        monthReturn: null,
        annualizedVol: null,
        avgVol20: null,
        latestVol: null,
        sma50: null,
        latestClose: latest,
        pointsCount: navs.length,
      };
    }

    return null;
  }, [series]);

  const fmtPct = (v: number | null | undefined) => {
    if (v === null || v === undefined || !Number.isFinite(v)) return "—";
    return `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`;
  };

  const fmtVol = (v: number | null | undefined) => {
    if (v === null || v === undefined || !Number.isFinite(v) || v <= 0) return "—";
    if (v >= 1e7) return `${(v / 1e7).toFixed(2)} Cr`;
    if (v >= 1e5) return `${(v / 1e5).toFixed(2)} L`;
    if (v >= 1e3) return `${(v / 1e3).toFixed(1)} K`;
    return String(Math.round(v));
  };

  return (
    <div className="stack-lg">
      <div className="page-header">
        <div className="page-header-copy">
          <div className="row" style={{ gap: 10, alignItems: "baseline", flexWrap: "wrap" }}>
            <h1>{meta?.name ?? assetId}</h1>
            {meta?.symbol && (
              <span className="mono small muted" style={{ fontWeight: 600 }}>
                {meta.symbol}
              </span>
            )}
          </div>
          <p className="small muted">
            {meta ? ASSET_TYPE_LABELS[meta.asset_type] : "NSE Equity"}
            {meta?.sector ? ` · ${meta.sector}` : ""}
            {" · "}
            {mode === "checking" || seriesLoading
              ? "Loading chart data…"
              : series
                ? `Updated ${formatTimestamp(series.as_of)}`
                : error
                  ? "Chart unavailable"
                  : "No chart data"}
          </p>
        </div>
        <div className="page-actions">
          {displayPrice ? (
            <span className="tabular display-font" style={{ fontSize: 26, fontWeight: 600, letterSpacing: "-0.025em", marginRight: 4 }}>
              {formatInr(displayPrice)}
            </span>
          ) : mode === "checking" || seriesLoading ? (
            <span className="small muted" style={{ marginRight: 4 }}>
              Loading quote…
            </span>
          ) : null}
          {meta && meta.change_label && meta.change_label !== "—" ? (
            <Badge
              label={
                meta.change_dir === "up"
                  ? `▲ ${meta.change_label}`
                  : meta.change_dir === "down"
                    ? `▼ ${meta.change_label}`
                    : meta.change_label
              }
              tone={meta.status === "stale" ? "warning" : meta.change_dir === "up" ? "positive" : meta.change_dir === "down" ? "negative" : "neutral"}
            />
          ) : null}
          <button
            type="button"
            className={`side-ai-toggle-pill ${sideAiOpen ? "is-active" : ""}`}
            onClick={() => setSideAiOpen((v) => !v)}
            aria-expanded={sideAiOpen}
            title={sideAiOpen ? "Hide Side AI chat" : "Open Side AI chat"}
          >
            <IconSparkles size={13} />
            <span>AI</span>
          </button>
          <Link
            href={`/research?instrumentId=${encodeURIComponent(assetId)}&name=${encodeURIComponent(meta?.name ?? assetId)}&exchange=${encodeURIComponent(assetId.split(":")[1] || "")}&prompt=${encodeURIComponent(`Analyze ${meta?.name ?? assetId} (${assetId}) with its current price and key risks.`)}`}
            className="btn btn-sm btn-primary"
          >
            Deep Research
          </Link>
          {runId && (
            <Link
              href={`/sessions/00000000-0000-0000-0000-000000000001/runs/${encodeURIComponent(runId)}`}
              className="btn btn-sm"
            >
              Back to Report
            </Link>
          )}
        </div>
      </div>

      <div className={sideAiOpen ? "explorer-split explorer-split-with-ai" : "explorer-split"}>
        {sideAiOpen && (
          <SideAiPanel
            instrumentId={assetId}
            instrumentName={meta?.name}
            symbol={meta?.symbol}
            assetType={meta?.asset_type}
            priceInr={displayPrice || undefined}
            changeLabel={meta?.change_label}
            demoThesis={meta?.thesis}
            demoRisks={meta?.risks}
            demoCatalysts={meta?.catalysts}
            demoInvalidation={meta?.invalidation}
            title="Stock AI"
            onClose={() => setSideAiOpen(false)}
          />
        )}
        <div className="stack-lg">
          {isCommodityAsset(assetId) && (
            <div className="banner banner-info">
              <strong>Commodity exposure vehicle vs benchmark</strong>
              <span>
                {meta?.vehicle_note ??
                  "Investable vehicle is this INR ETF/Fund. Underlying commodity benchmark/spot series is a separate research input."}
              </span>
            </div>
          )}

          {isFundAsset(assetId) && !isCommodityAsset(assetId) && (
            <div className="banner banner-info">
              <strong>Mutual Fund NAV semantics</strong>
              <span>
                Displays published NAV line history only (never OHLC candles). Future applicable allotment NAV is
                uncertain until order processing.
              </span>
            </div>
          )}

          {decision && decisionMeta && (
            <div className="card card-tight row-between">
              <div className="row" style={{ gap: 10 }}>
                <Badge label={`Report decision: ${decisionMeta.label}`} tone={decisionMeta.tone} />
                <span className="mono small">{decision.reason_code}</span>
              </div>
              <span className="small muted">Stage: {decision.stage}</span>
            </div>
          )}

          <div className="tabs-bar" role="tablist" aria-label="Stock analysis sections">
            {(
              [
                ["overview", "Price Chart"],
                ["metrics", "Key Metrics"],
                ["peers", `Similar Stocks (${peers.length})`],
              ] as Array<[TabId, string]>
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={activeTab === id}
                className={`tab-btn ${activeTab === id ? "active" : ""}`}
                onClick={() => setActiveTab(id)}
              >
                {label}
              </button>
            ))}
          </div>

          {activeTab === "overview" && (
            <section className="card stack">
              {seriesLoading ? (
                <div className="banner banner-info" role="status">
                  <strong>Loading price &amp; historical chart…</strong>
                  <span>Fetching latest observations for {meta?.name ?? assetId}.</span>
                </div>
              ) : error ? (
                <div className="banner banner-negative" role="alert">
                  <strong>Unable to load chart</strong>
                  <span>{error}</span>
                  <div style={{ marginTop: 8 }}>
                    <Link href="/workspace" className="btn btn-sm">
                      Back to Market Overview
                    </Link>
                  </div>
                </div>
              ) : series ? (
                <>
                  <div className="row-between">
                    <span className="small muted">
                      {series.synthetic
                        ? "Demo fixture series (not live market data)"
                        : series.series_type === "nav"
                          ? "Published daily NAV history"
                          : "NSE Daily OHLCV history (1 Year)"}
                    </span>
                    <Badge
                      label={series.synthetic ? "Demo Data" : series.series_type === "nav" ? "NAV History" : "Live NSE"}
                      tone={series.synthetic ? "warning" : "positive"}
                    />
                  </div>
                  <AssetChart series={series} />
                </>
              ) : (
                <div className="banner banner-info">
                  <strong>No chart data for {meta?.name ?? assetId}</strong>
                  <span>Select another stock from the watchlist on the right.</span>
                </div>
              )}
            </section>
          )}

          {activeTab === "metrics" && (
            <div className="stack-lg">
              <section className="card stack">
                <div className="row-between">
                  <h2>Key Price &amp; Range Metrics</h2>
                  {computedStats && (
                    <span className="small muted">{computedStats.pointsCount} trading sessions</span>
                  )}
                </div>

                {meta?.metrics && meta.metrics.length > 0 ? (
                  <div className="grid-3">
                    {meta.metrics.map((m) => (
                      <div key={m.label} className="kpi">
                        <span className="kpi-label">{m.label}</span>
                        <span className="kpi-value" style={{ fontSize: 16 }}>
                          {m.value}
                        </span>
                        {m.hint && <span className="small muted">{m.hint}</span>}
                      </div>
                    ))}
                  </div>
                ) : computedStats ? (
                  <div className="grid-3">
                    <div className="kpi">
                      <span className="kpi-label">Last Price</span>
                      <span className="kpi-value tabular" style={{ fontSize: 16 }}>
                        {displayPrice ? formatInr(displayPrice) : "—"}
                      </span>
                      <span className="small muted">{meta?.change_label && meta.change_label !== "—" ? `Day: ${meta.change_label}` : "Latest close"}</span>
                    </div>
                    <div className="kpi">
                      <span className="kpi-label">1Y High / Low</span>
                      <span className="kpi-value tabular" style={{ fontSize: 15 }}>
                        {computedStats.periodHigh ? formatInr(computedStats.periodHigh.toFixed(2)) : "—"}
                      </span>
                      <span className="small muted">
                        Low: {computedStats.periodLow ? formatInr(computedStats.periodLow.toFixed(2)) : "—"}
                      </span>
                    </div>
                    <div className="kpi">
                      <span className="kpi-label">1M / 1Y Return</span>
                      <span className="kpi-value tabular" style={{ fontSize: 16 }}>
                        {fmtPct(computedStats.periodReturn)}
                      </span>
                      <span className="small muted">1M: {fmtPct(computedStats.monthReturn)}</span>
                    </div>
                    <div className="kpi">
                      <span className="kpi-label">Annualized Volatility</span>
                      <span className="kpi-value tabular" style={{ fontSize: 16 }}>
                        {computedStats.annualizedVol != null ? `${computedStats.annualizedVol.toFixed(1)}%` : "—"}
                      </span>
                      <span className="small muted">Based on daily closes</span>
                    </div>
                    <div className="kpi">
                      <span className="kpi-label">Volume (Latest / 20D Avg)</span>
                      <span className="kpi-value tabular" style={{ fontSize: 16 }}>
                        {fmtVol(computedStats.latestVol)}
                      </span>
                      <span className="small muted">20D Avg: {fmtVol(computedStats.avgVol20)}</span>
                    </div>
                    <div className="kpi">
                      <span className="kpi-label">50-Day Moving Avg</span>
                      <span className="kpi-value tabular" style={{ fontSize: 16 }}>
                        {computedStats.sma50 ? formatInr(computedStats.sma50.toFixed(2)) : "—"}
                      </span>
                      <span className="small muted">
                        {computedStats.sma50 && computedStats.latestClose
                          ? computedStats.latestClose >= computedStats.sma50
                            ? "Trading above 50D SMA"
                            : "Trading below 50D SMA"
                          : meta?.sector ?? "NSE Equity"}
                      </span>
                    </div>
                  </div>
                ) : (
                  <p className="small muted">
                    {seriesLoading ? "Computing metrics from historical series…" : "Load a stock with price history to view key metrics."}
                  </p>
                )}
              </section>

              <section className="card stack">
                <div className="row-between">
                  <h2>Trend &amp; Research Summary</h2>
                  <Link
                    href={`/research?instrumentId=${encodeURIComponent(assetId)}&name=${encodeURIComponent(meta?.name ?? assetId)}&exchange=${encodeURIComponent(assetId.split(":")[1] || "")}&prompt=${encodeURIComponent(`Build a concise investment thesis, key risks, and catalysts for ${meta?.name ?? assetId} (${assetId}).`)}`}
                    className="btn btn-sm btn-primary"
                  >
                    Run Deep AI Analysis
                  </Link>
                </div>
                {meta?.thesis && meta.risks?.length > 0 ? (
                  <>
                    <p>{meta.thesis}</p>
                    <div className="grid-2" style={{ marginTop: 6 }}>
                      <div className="stack" style={{ gap: 6 }}>
                        <h3>Key Risks</h3>
                        <ul style={{ margin: 0, paddingLeft: 18 }} className="small muted">
                          {meta.risks.map((r) => (
                            <li key={r}>{r}</li>
                          ))}
                        </ul>
                      </div>
                      <div className="stack" style={{ gap: 6 }}>
                        <h3>Catalysts &amp; Milestones</h3>
                        <ul style={{ margin: 0, paddingLeft: 18 }} className="small muted">
                          {meta.catalysts.map((c) => (
                            <li key={c}>{c}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                    {meta.invalidation && (
                      <div className="banner banner-warning" style={{ marginTop: 4 }}>
                        <strong>Invalidation point</strong>
                        <span>{meta.invalidation}</span>
                      </div>
                    )}
                  </>
                ) : computedStats ? (
                  <p className="small muted" style={{ lineHeight: 1.6 }}>
                    <strong>{meta?.name ?? assetId}</strong>
                    {meta?.sector ? ` (${meta.sector})` : ""} is currently{" "}
                    {computedStats.sma50 && computedStats.latestClose
                      ? computedStats.latestClose >= computedStats.sma50
                        ? `trading above its 50-day moving average (${formatInr(computedStats.sma50.toFixed(2))})`
                        : `trading below its 50-day moving average (${formatInr(computedStats.sma50.toFixed(2))})`
                      : "tracked on NSE"}
                    {computedStats.periodReturn != null
                      ? ` with a 1-year return of ${fmtPct(computedStats.periodReturn)}`
                      : ""}
                    {computedStats.annualizedVol != null
                      ? ` and annualized volatility of ${computedStats.annualizedVol.toFixed(1)}%`
                      : ""}
                    . Use <strong>Stock AI</strong> on the left or click <strong>Run Deep AI Analysis</strong> for a full fundamental &amp; risk thesis.
                  </p>
                ) : (
                  <p className="small muted">
                    Use <strong>Stock AI</strong> on the left or <strong>Run Deep AI Analysis</strong> to generate a live research thesis for {meta?.name ?? assetId}.
                  </p>
                )}
              </section>

              {evidence && (
                <section className="card stack">
                  <h2>Data Source &amp; Provenance</h2>
                  <div className="stack" style={{ gap: 6, fontSize: 13 }}>
                    <div>
                      <strong>Evidence ID:</strong> <span className="mono">{evidence.evidence_id}</span>
                    </div>
                    <div>
                      <strong>Locator:</strong> {evidence.locator}
                    </div>
                    <div>
                      <strong>Retrieved:</strong> {formatTimestamp(evidence.retrieved_at)}
                    </div>
                  </div>
                </section>
              )}
            </div>
          )}

          {activeTab === "peers" && (
            <section className="card stack">
              <h2>Similar Stocks &amp; Category Peers</h2>
              {peers.length === 0 ? (
                <p className="muted small">No other stocks in this category right now.</p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Stock</th>
                        <th>Sector</th>
                        <th className="num">Price</th>
                        <th className="num">Day Change</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {peers.map((p) => (
                        <tr key={p.instrument_id}>
                          <td>
                            <Link
                              href={`/assets/${encodeURIComponent(p.instrument_id)}${runId ? `?runId=${encodeURIComponent(runId)}` : ""}`}
                              style={{ fontWeight: 600, display: "block" }}
                            >
                              {p.name && p.name !== p.instrument_id ? p.name : p.instrument_id}
                            </Link>
                            <span className="small muted mono">{p.symbol || p.instrument_id}</span>
                          </td>
                          <td className="small muted">{p.sector || ASSET_TYPE_LABELS[p.asset_type]}</td>
                          <td className="num tabular">{p.latest_price_inr ? formatInr(p.latest_price_inr) : "—"}</td>
                          <td
                            className={`num tabular ${p.change_dir === "up" ? "text-pos" : p.change_dir === "down" ? "text-neg" : "muted"}`}
                          >
                            {p.change_label || "—"}
                          </td>
                          <td>
                            <Badge
                              label={p.active ? "Active" : "Inactive"}
                              tone={p.active ? "positive" : "negative"}
                            />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}
        </div>

        <aside className="card card-tight stack" aria-label="Stocks and ETFs watchlist">
          <div className="row-between">
            <h2 style={{ fontSize: 14 }}>Stocks &amp; ETFs</h2>
            <Badge
              label={
                mode === "checking"
                  ? "Loading…"
                  : mode === "demo"
                    ? "Demo"
                    : "Live NSE"
              }
              tone={mode === "demo" ? "neutral" : "positive"}
            />
          </div>
          <p className="small muted">
            {mode === "checking" || watchlistLoading
              ? "Loading stocks…"
              : `${watchlistTotal.toLocaleString("en-IN")} tracked instruments`}
          </p>
          <div style={{ position: "relative" }}>
            <IconSearch
              size={13}
              style={{
                position: "absolute",
                left: 10,
                top: "50%",
                transform: "translateY(-50%)",
                color: "var(--text-muted)",
                pointerEvents: "none",
              }}
            />
            <input
              type="search"
              className="input"
              value={watchlistQuery}
              onChange={(e) => {
                setWatchlistQuery(e.target.value);
                setWatchlistPage(1);
              }}
              placeholder="Search all stocks by name or ISIN…"
              aria-label="Search instrument universe"
              style={{ paddingLeft: 29, minHeight: 32, fontSize: 12.5 }}
            />
          </div>
          <select
            aria-label="Filter universe by asset category"
            className="select"
            style={{ height: 32, fontSize: 12.5 }}
            value={universeFilter}
            onChange={(e) => {
              setUniverseFilter(e.target.value as "all" | AssetType);
              setWatchlistPage(1);
            }}
          >
            <option value="all">All categories ({watchlistLoading ? "…" : watchlistTotal.toLocaleString("en-IN")})</option>
            <option value="equity">Equities</option>
            <option value="etf">ETFs</option>
            <option value="open_end_fund">Mutual Funds</option>
            <option value="commodity_etf">Commodity ETF</option>
            <option value="commodity_fund">Commodity FoF</option>
          </select>
          <div className="stack" style={{ gap: 4 }}>
            {filteredUniverse.map((inst) => {
              const active = inst.instrument_id === assetId;
              const href = `/assets/${encodeURIComponent(inst.instrument_id)}${runId ? `?runId=${encodeURIComponent(runId)}` : ""}`;
              return (
                <Link
                  key={inst.instrument_id}
                  href={href}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    padding: "8px 10px",
                    borderRadius: "var(--radius-sm)",
                    background: active ? "var(--accent-soft)" : "transparent",
                    color: active ? "var(--accent)" : "var(--text-primary)",
                    border: active ? "1px solid var(--accent-border)" : "1px solid transparent",
                    textDecoration: "none",
                  }}
                >
                  <div className="stack" style={{ gap: 1, minWidth: 0 }}>
                    <strong style={{ fontSize: 13, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                      {inst.symbol || (inst.name && inst.name !== inst.instrument_id ? inst.name : inst.instrument_id)}
                    </strong>
                    <span className="small muted" style={{ fontSize: 11, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                      {inst.name && inst.name !== inst.instrument_id ? inst.name : ASSET_TYPE_LABELS[inst.asset_type]}
                    </span>
                  </div>
                  <div className="stack" style={{ gap: 1, alignItems: "flex-end" }}>
                    <span className="tabular" style={{ fontSize: 13, fontWeight: 600 }}>
                      {inst.latest_price_inr ? formatInr(inst.latest_price_inr) : "—"}
                    </span>
                    <span
                      className={inst.change_dir === "up" ? "text-pos" : inst.change_dir === "down" ? "text-neg" : "muted"}
                      style={{ fontSize: 11 }}
                    >
                      {inst.change_label}
                    </span>
                  </div>
                </Link>
              );
            })}
          </div>
          {watchlistTotalPages > 1 && (
            <div className="row-between" style={{ paddingTop: 6, borderTop: "1px solid var(--border)" }}>
              <button
                type="button"
                className="btn btn-sm"
                disabled={watchlistCurrentPage <= 1}
                onClick={() => setWatchlistPage((p) => Math.max(1, p - 1))}
              >
                Prev
              </button>
              <span className="small muted tabular">
                {watchlistCurrentPage.toLocaleString("en-IN")} / {watchlistTotalPages.toLocaleString("en-IN")}
              </span>
              <button
                type="button"
                className="btn btn-sm"
                disabled={watchlistCurrentPage >= watchlistTotalPages}
                onClick={() => setWatchlistPage((p) => Math.min(watchlistTotalPages, p + 1))}
              >
                Next
              </button>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
