"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { parseApiError } from "@/api/client-wrapper/errors";
import type { AssetSeries, AssetType, CandidateDecision } from "@/api/client-wrapper/types";
import { AssetChart } from "@/components/charts/AssetChart";
import { Badge } from "@/components/ui/Badge";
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
import { useInstruments } from "@/lib/use-instruments";

type TabId = "overview" | "metrics" | "peers" | "evidence";

export default function AssetWorkspacePage() {
  const params = useParams<{ assetId: string }>();
  const searchParams = useSearchParams();
  const assetId = decodeURIComponent(params.assetId);
  const runId = searchParams.get("runId");
  const { mode } = useWorkspace();
  const instruments = useInstruments();

  const [series, setSeries] = useState<AssetSeries | null>(null);
  const [decision, setDecision] = useState<CandidateDecision | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [universeFilter, setUniverseFilter] = useState<"all" | AssetType>("all");
  const [watchlistQuery, setWatchlistQuery] = useState("");
  const [watchlistPage, setWatchlistPage] = useState(1);
  const WATCHLIST_PAGE_SIZE = 25;

  const meta = useMemo(
    () => instruments.find((i) => i.instrument_id === assetId) ?? null,
    [assetId, instruments],
  );

  const filteredUniverseAll = useMemo(() => {
    const q = watchlistQuery.trim().toLowerCase();
    return instruments.filter((i) => {
      if (universeFilter !== "all" && i.asset_type !== universeFilter) return false;
      if (q && !i.instrument_id.toLowerCase().includes(q) && !(i.name ?? "").toLowerCase().includes(q)) return false;
      return true;
    });
  }, [universeFilter, instruments, watchlistQuery]);

  const watchlistTotalPages = Math.max(1, Math.ceil(filteredUniverseAll.length / WATCHLIST_PAGE_SIZE));
  const watchlistCurrentPage = Math.min(watchlistPage, watchlistTotalPages);
  const filteredUniverse = useMemo(
    () =>
      filteredUniverseAll.slice(
        (watchlistCurrentPage - 1) * WATCHLIST_PAGE_SIZE,
        watchlistCurrentPage * WATCHLIST_PAGE_SIZE,
      ),
    [filteredUniverseAll, watchlistCurrentPage],
  );

  const loadAsset = useCallback(async () => {
    setError(null);
    if (mode === "demo") {
      const s = demoAdapter.getSeries(assetId);
      setSeries(s);
      if (runId) {
        const rep = demoAdapter.getReport(runId, 1);
        setDecision(rep?.candidates.find((c) => c.instrument_id === assetId) ?? null);
      } else {
        setDecision(null);
      }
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
    }
  }, [assetId, mode, runId]);

  useEffect(() => {
    loadAsset();
  }, [loadAsset]);

  const evidence = mode === "demo" ? DEMO_EVIDENCE[`evidence-${assetId}`] : undefined;
  const decisionMeta = decision ? candidateStatusMeta(decision.status) : null;
  const peers = useMemo(
    () =>
      instruments
        .filter((i) => meta && i.asset_type === meta.asset_type && i.instrument_id !== assetId)
        .slice(0, 50),
    [assetId, meta, instruments],
  );

  return (
    <div className="stack-lg">
      <div className="page-header">
        <div className="page-header-copy">
          <h1>{meta?.name ?? assetId}</h1>
          <p className="small muted">
            {meta
              ? `${ASSET_TYPE_LABELS[meta.asset_type]} · ${meta.sector}`
              : mode === "live"
                ? "Live catalog instrument"
                : "Synthetic instrument"}{" "}
            · {series ? `As of ${formatTimestamp(series.as_of)}` : "Loading series…"}
          </p>
        </div>
        <div className="page-actions">
          {meta && (
            <span className="tabular display-font" style={{ fontSize: 26, fontWeight: 500, letterSpacing: "-0.025em", marginRight: 4 }}>
              {meta.latest_price_inr ? formatInr(meta.latest_price_inr) : "Quote unavailable"}
            </span>
          )}
          {meta && (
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
          )}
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

      <div className="filter-pills" role="tablist" aria-label="Filter fixture universe by asset family">
        {(
          [
            ["all", `All instruments (${instruments.length})`],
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
            aria-selected={universeFilter === val}
            className={`filter-pill ${universeFilter === val ? "active" : ""}`}
            onClick={() => setUniverseFilter(val)}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="explorer-split">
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

          <div className="tabs-bar" role="tablist" aria-label="Instrument research sections">
            {(
              [
                ["overview", "Price / NAV Chart"],
                ["metrics", "Metrics & Thesis"],
                ["peers", `Peer Comparison (${peers.length})`],
                ["evidence", "Evidence & Rights"],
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
              {error ? (
                <div className="banner banner-negative" role="alert">
                  <strong>Unable to load series</strong>
                  <span>{error}</span>
                </div>
              ) : series ? (
                <>
                  <div className="row-between">
                    <span className="small muted">
                      {series.synthetic
                        ? "Synthetic fixture series (not live market data)"
                        : "Authoritative daily OHLC history via Upstox (read-only)"}
                    </span>
                    <Badge
                      label={series.synthetic ? "Synthetic" : "Upstox OHLC"}
                      tone={series.synthetic ? "warning" : "positive"}
                    />
                  </div>
                  <AssetChart series={series} />
                </>
              ) : (
                <div className="banner banner-info">
                  <strong>No series returned for {assetId}</strong>
                  <span>
                    {mode === "live"
                      ? "Historical observations are unavailable for this instrument under the active provider."
                      : "Try selecting one of the canonical synthetic instruments on the right."}
                  </span>
                </div>
              )}
            </section>
          )}

          {activeTab === "metrics" && meta && (
            <div className="stack-lg">
              {meta.metrics.length === 0 ? (
                <section className="card stack">
                  <h2>Instrument Metrics &amp; Thesis</h2>
                  <p className="small muted">
                    Fundamental ratios, sector classification, and thesis commentary are not bundled in the live Upstox
                    quote/history path. Open a published research run report to inspect verified candidate findings.
                  </p>
                </section>
              ) : (
                <>
                  <section className="card stack">
                    <h2>Instrument Metrics</h2>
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
                  </section>

                  <section className="card stack">
                    <h2>Research Thesis &amp; Invalidation</h2>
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
                        <h3>Catalysts &amp; Data Milestones</h3>
                        <ul style={{ margin: 0, paddingLeft: 18 }} className="small muted">
                          {meta.catalysts.map((c) => (
                            <li key={c}>{c}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                    <div className="banner banner-warning" style={{ marginTop: 4 }}>
                      <strong>Invalidation point</strong>
                      <span>{meta.invalidation}</span>
                    </div>
                  </section>
                </>
              )}
            </div>
          )}

          {activeTab === "peers" && (
            <section className="card stack">
              <h2>Same-category fixture peers</h2>
              {peers.length === 0 ? (
                <p className="muted small">
                  No other fixture instruments share this asset category in G0 baseline.
                </p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Instrument</th>
                        <th>Status</th>
                        <th className="num">Quote / NAV</th>
                        <th>Freshness</th>
                      </tr>
                    </thead>
                    <tbody>
                      {peers.map((p) => (
                        <tr key={p.instrument_id}>
                          <td>
                            <Link
                              href={`/assets/${encodeURIComponent(p.instrument_id)}${runId ? `?runId=${encodeURIComponent(runId)}` : ""}`}
                              style={{ fontWeight: 600 }}
                            >
                              {p.instrument_id}
                            </Link>
                          </td>
                          <td>
                            <Badge
                              label={p.active ? "Active" : "Inactive"}
                              tone={p.active ? "positive" : "negative"}
                            />
                          </td>
                          <td className="num">{formatInr(p.latest_price_inr)}</td>
                          <td>
                            <Badge
                              label={p.status === "ok" ? "Fresh" : "Stale"}
                              tone={p.status === "ok" ? "neutral" : "warning"}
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

          {activeTab === "evidence" && (
            <section className="card stack">
              <h2>Provenance &amp; Usage Rights</h2>
              {!evidence ? (
                <p className="muted small">No evidence record bundled for {assetId}.</p>
              ) : (
                <div className="stack" style={{ gap: 6, fontSize: 13 }}>
                  <div>
                    <strong>Evidence ID:</strong> <span className="mono">{evidence.evidence_id}</span>
                  </div>
                  <div>
                    <strong>Artifact ID:</strong> <span className="mono">{evidence.artifact_id}</span>
                  </div>
                  <div>
                    <strong>Locator:</strong> {evidence.locator}
                  </div>
                  <div>
                    <strong>SHA-256 Digest:</strong>{" "}
                    <span className="mono" style={{ wordBreak: "break-all" }}>
                      {evidence.digest}
                    </span>
                  </div>
                  <div>
                    <strong>Retrieved:</strong> {formatTimestamp(evidence.retrieved_at)}
                  </div>
                  <div className="row" style={{ gap: 6, marginTop: 6 }}>
                    <Badge label={`local_storage: ${evidence.rights.local_storage}`} tone="neutral" />
                    <Badge label={`local_model: ${evidence.rights.local_model}`} tone="neutral" />
                    <Badge label={`hosted_model: ${evidence.rights.hosted_model}`} tone="neutral" />
                    <Badge label={`export: ${evidence.rights.export}`} tone="neutral" />
                  </div>
                </div>
              )}
            </section>
          )}
        </div>

        <aside className="card card-tight stack" aria-label="Fixture universe watchlist">
          <div className="row-between">
            <h2 style={{ fontSize: 14 }}>Instrument universe</h2>
            <Badge label={mode === "demo" ? "Synthetic" : "Provider catalog"} tone="neutral" />
          </div>
          <p className="small muted">
            {mode === "demo"
              ? "Canonical synthetic examples"
              : `${filteredUniverseAll.length.toLocaleString("en-IN")} authorized NSE/BSE identities. Quotes load on demand.`}
          </p>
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
            style={{ minHeight: 32, fontSize: 12.5 }}
          />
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
                  <div className="stack" style={{ gap: 1 }}>
                    <strong style={{ fontSize: 13 }}>{inst.instrument_id}</strong>
                    <span className="small muted" style={{ fontSize: 11 }}>
                      {inst.name && inst.name !== inst.instrument_id ? inst.name : ASSET_TYPE_LABELS[inst.asset_type]}
                    </span>
                  </div>
                  <div className="stack" style={{ gap: 1, alignItems: "flex-end" }}>
                    <span className="tabular" style={{ fontSize: 13, fontWeight: 600 }}>
                      {formatInr(inst.latest_price_inr)}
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
