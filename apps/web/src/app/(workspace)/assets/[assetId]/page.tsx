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
import { DEMO_EVIDENCE, DEMO_INSTRUMENTS } from "@/lib/demo-fixtures";
import {
  ASSET_TYPE_LABELS,
  candidateStatusMeta,
  formatInr,
  formatTimestamp,
  isCommodityAsset,
  isFundAsset,
} from "@/lib/format";
import { useWorkspace } from "@/lib/workspace-context";

type TabId = "overview" | "metrics" | "peers" | "evidence";

export default function AssetWorkspacePage() {
  const params = useParams<{ assetId: string }>();
  const searchParams = useSearchParams();
  const assetId = decodeURIComponent(params.assetId);
  const runId = searchParams.get("runId");
  const { mode } = useWorkspace();

  const [series, setSeries] = useState<AssetSeries | null>(null);
  const [decision, setDecision] = useState<CandidateDecision | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [universeFilter, setUniverseFilter] = useState<"all" | AssetType>("all");

  const meta = useMemo(
    () => DEMO_INSTRUMENTS.find((i) => i.instrument_id === assetId) ?? null,
    [assetId],
  );

  const filteredUniverse = useMemo(
    () =>
      universeFilter === "all"
        ? DEMO_INSTRUMENTS
        : DEMO_INSTRUMENTS.filter((i) => i.asset_type === universeFilter),
    [universeFilter],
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

  const evidence = DEMO_EVIDENCE[`evidence-${assetId}`];
  const decisionMeta = decision ? candidateStatusMeta(decision.status) : null;
  const peers = useMemo(
    () => DEMO_INSTRUMENTS.filter((i) => meta && i.asset_type === meta.asset_type && i.instrument_id !== assetId),
    [assetId, meta],
  );

  return (
    <div className="stack-lg">
      <div className="row-between">
        <div>
          <h1>{assetId}</h1>
          <p className="small muted">
            {meta ? `${ASSET_TYPE_LABELS[meta.asset_type]} · ${meta.sector}` : "Synthetic instrument"} ·{" "}
            {series ? `As of ${formatTimestamp(series.as_of)}` : "Loading series…"}
          </p>
        </div>
        <div className="row">
          {meta && (
            <span className="tabular" style={{ fontSize: 22, fontWeight: 700 }}>
              {formatInr(meta.latest_price_inr)}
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
            ["all", `All fixture instruments (${DEMO_INSTRUMENTS.length})`],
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
                <AssetChart series={series} />
              ) : (
                <div className="banner banner-info">
                  <strong>No series returned for {assetId}</strong>
                  <span>Try selecting one of the 9 canonical fixture instruments on the right.</span>
                </div>
              )}
            </section>
          )}

          {activeTab === "metrics" && meta && (
            <div className="stack-lg">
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
            <h2 style={{ fontSize: 14 }}>Fixture Watchlist</h2>
            <Badge label="Synthetic (9)" tone="neutral" />
          </div>
          <p className="small muted">
            Canonical G0 synthetic universe only — does not claim live exchange listings.
          </p>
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
                    border: active ? "1px solid var(--accent)" : "1px solid transparent",
                    textDecoration: "none",
                  }}
                >
                  <div className="stack" style={{ gap: 1 }}>
                    <strong style={{ fontSize: 13 }}>{inst.instrument_id}</strong>
                    <span className="small muted" style={{ fontSize: 11 }}>
                      {ASSET_TYPE_LABELS[inst.asset_type]}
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
        </aside>
      </div>
    </div>
  );
}
