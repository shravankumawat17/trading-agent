"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { parseApiError } from "@/api/client-wrapper/errors";
import type { AssetSeries, ResearchReport } from "@/api/client-wrapper/types";
import { AssetChart } from "@/components/charts/AssetChart";
import { Badge } from "@/components/ui/Badge";
import { candidateStatusMeta, formatInr, formatTimestamp, isCommodityAsset, isFundAsset } from "@/lib/format";

const FIXTURE_ASSETS = ["EQ-A", "EQ-B", "EQ-C", "EQ-D", "EQ-E", "ETF-A", "MF-A", "GOLD-A", "GOLD-F"];

function AssetWorkspaceContent() {
  const params = useParams<{ assetId: string }>();
  const searchParams = useSearchParams();
  const assetId = decodeURIComponent(params.assetId);
  const runId = searchParams.get("runId");

  const [series, setSeries] = useState<AssetSeries | null>(null);
  const [report, setReport] = useState<ResearchReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setError(null);
      setSeries(null);
      setReport(null);
      const client = createApiClient();
      const seriesRes = await client.GET("/api/v1/assets/{asset_id}/series", {
        params: { path: { asset_id: assetId } },
      });
      if (!active) return;
      if (seriesRes.data) {
        setSeries(seriesRes.data);
      } else {
        const parsed = parseApiError(seriesRes.error, seriesRes.response?.status ?? 0);
        setError(`${parsed.code}: ${parsed.message}`);
      }

      if (runId) {
        const repRes = await client.GET("/api/v1/assets/{asset_id}/reports", {
          params: { path: { asset_id: assetId }, query: { runId } },
        });
        if (active && repRes.data) {
          setReport(repRes.data);
        }
      }
    };
    load();
    return () => {
      active = false;
    };
  }, [assetId, runId]);

  const decision = report?.candidates.find((c) => c.instrument_id === assetId);
  const commodity = isCommodityAsset(assetId);
  const fund = isFundAsset(assetId);

  return (
    <div className="stack">
      <div className="row-between">
        <div>
          <p className="small muted">Asset Research Workspace</p>
          <h1 className="mono">{assetId}</h1>
        </div>
        <div className="row">
          <Badge label={fund ? "NAV Series" : "OHLC Series"} tone="info" />
          {commodity && <Badge label="Commodity Vehicle" tone="warning" />}
          {series?.synthetic && <Badge label="Synthetic Fixture" tone="warning" />}
        </div>
      </div>

      <nav className="row" aria-label="Switch synthetic instrument">
        {FIXTURE_ASSETS.map((id) => (
          <Link
            key={id}
            href={`/assets/${encodeURIComponent(id)}${runId ? `?runId=${encodeURIComponent(runId)}` : ""}`}
            className={`btn btn-sm ${id === assetId ? "btn-primary" : ""}`}
          >
            {id}
          </Link>
        ))}
      </nav>

      {commodity && (
        <div className="banner banner-info">
          <strong>Commodity exposure vehicle</strong>
          <span>
            Underlying commodity spot/reference prices are research inputs; {assetId} is the investable fund/ETF
            vehicle. Separate reference price from vehicle market price/NAV.
          </span>
        </div>
      )}

      {fund && (
        <div className="banner banner-info">
          <strong>Open-ended / FoF NAV presentation</strong>
          <span>Mutual fund and commodity fund series display dated NAV points only — never fabricated OHLC candles.</span>
        </div>
      )}

      {error && (
        <div className="banner banner-negative" role="alert">
          <strong>Could not load asset series</strong>
          <span>{error}</span>
        </div>
      )}

      <section className="card stack" aria-labelledby="chart-heading">
        <div className="row-between">
          <h2 id="chart-heading">{series?.series_type === "nav" ? "Historical NAV" : "Historical OHLC"}</h2>
          <span className="small muted">
            As of: {series ? formatTimestamp(series.as_of) : "—"} · Source: synthetic fixture
          </span>
        </div>
        {series ? <AssetChart series={series} /> : <p className="muted">Loading series...</p>}
      </section>

      {decision && report && (
        <section className="card stack" aria-labelledby="decision-heading">
          <div className="row-between">
            <h2 id="decision-heading">Report Decision Context</h2>
            <Badge label={candidateStatusMeta(decision.status).label} tone={candidateStatusMeta(decision.status).tone} />
          </div>
          <div className="grid-4">
            <div className="kpi">
              <span className="kpi-label">Stage</span>
              <span className="kpi-value" style={{ fontSize: 15 }}>
                {decision.stage}
              </span>
            </div>
            <div className="kpi">
              <span className="kpi-label">Reason Code</span>
              <span className="kpi-value mono" style={{ fontSize: 13 }}>
                {decision.reason_code}
              </span>
            </div>
            <div className="kpi">
              <span className="kpi-label">Snapshot Price / NAV</span>
              <span className="kpi-value">{formatInr(decision.price_inr)}</span>
            </div>
            <div className="kpi">
              <span className="kpi-label">Report Outcome</span>
              <span className="kpi-value" style={{ fontSize: 15 }}>
                {report.outcome}
              </span>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}

export default function AssetWorkspacePage() {
  return (
    <Suspense fallback={<div className="card"><p className="muted">Loading asset workspace...</p></div>}>
      <AssetWorkspaceContent />
    </Suspense>
  );
}
