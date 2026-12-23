"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { createIdempotencyKey, parseApiError } from "@/api/client-wrapper/errors";
import type { EntryResult, PortfolioEntry, PortfolioValuation } from "@/api/client-wrapper/types";
import { Badge } from "@/components/ui/Badge";
import { IconRefresh } from "@/components/ui/Icons";
import { demoAdapter } from "@/lib/demo-adapter";
import { DEMO_INSTRUMENTS, DEMO_PORTFOLIO_ID, DEMO_RUN_ID, DEMO_SESSION_ID } from "@/lib/demo-fixtures";
import { formatInr, formatTimestamp } from "@/lib/format";
import { useWorkspace } from "@/lib/workspace-context";

export default function PortfolioPage() {
  const { mode, resetDemo } = useWorkspace();
  const [entries, setEntries] = useState<EntryResult[]>([]);
  const [valuation, setValuation] = useState<PortfolioValuation | null>(null);
  const [valuationNote, setValuationNote] = useState<string | null>(null);
  const [activePortfolioId, setActivePortfolioId] = useState<string>(DEMO_PORTFOLIO_ID);
  const [instrumentId, setInstrumentId] = useState("EQ-A");
  const [kind, setKind] = useState<PortfolioEntry["kind"]>("buy");
  const [quantity, setQuantity] = useState("4");
  const [priceInr, setPriceInr] = useState("905");
  const [feesInr, setFeesInr] = useState("10");
  const [executedAt, setExecutedAt] = useState("2026-12-21T09:00");
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadPortfolio = useCallback(async () => {
    setError(null);
    if (mode === "demo") {
      setEntries(demoAdapter.getEntries());
      const res = demoAdapter.getPortfolioValuation();
      setValuation(res.valuation);
      setValuationNote(res.note ?? null);
      return;
    }

    const client = createApiClient();
    try {
      let pid = activePortfolioId;
      const pListRes = await fetch("/api/v1/portfolios", { cache: "no-store" });
      if (pListRes.ok) {
        const pData = (await pListRes.json()) as { items?: Array<{ id: string; title: string }> };
        if (pData.items && pData.items.length > 0) {
          pid = pData.items[0].id;
          setActivePortfolioId(pid);
        }
      }
      const [sumRes, tlRes] = await Promise.all([
        client.GET("/api/v1/portfolios/{portfolio_id}/summary", {
          params: { path: { portfolio_id: pid } },
        }),
        client.GET("/api/v1/portfolios/{portfolio_id}/timeline", {
          params: { path: { portfolio_id: pid } },
        }),
      ]);
      if (tlRes.data) setEntries(tlRes.data);
      if (sumRes.data) {
        setValuation(sumRes.data);
        setValuationNote(null);
      } else {
        const parsed = parseApiError(sumRes.error, sumRes.response.status);
        setValuation(null);
        setValuationNote(`${parsed.code} (HTTP ${parsed.status}): ${parsed.message}`);
      }
    } catch (err) {
      const parsed = parseApiError(err, 0);
      setError(`${parsed.code}: ${parsed.message}`);
    }
  }, [mode, activePortfolioId]);

  useEffect(() => {
    loadPortfolio();
  }, [loadPortfolio]);

  const handleRecord = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    setError(null);

    if (!/^\d+(\.\d{1,4})?$/.test(quantity.trim()) || Number(quantity) <= 0) {
      setError("Quantity must be a positive decimal number.");
      return;
    }
    if (!/^\d+(\.\d{1,2})?$/.test(priceInr.trim()) || Number(priceInr) <= 0) {
      setError("Execution price must be a positive INR amount.");
      return;
    }
    if (!/^\d+(\.\d{1,2})?$/.test(feesInr.trim()) || Number(feesInr) < 0) {
      setError("Fees must be a non-negative INR amount.");
      return;
    }

    const entryBody: PortfolioEntry = {
      instrument_id: instrumentId.trim(),
      kind,
      quantity: quantity.trim(),
      price_inr: priceInr.trim(),
      fees_inr: feesInr.trim(),
      executed_at: new Date(executedAt).toISOString(),
      original_entry_id: null,
      report_id: null,
    };

    setSubmitting(true);
    try {
      if (mode === "demo") {
        demoAdapter.addEntry(entryBody);
        setFeedback(`Recorded synthetic ${kind.toUpperCase()} for ${entryBody.instrument_id} (${entryBody.quantity} units @ ${formatInr(entryBody.price_inr)}).`);
        loadPortfolio();
        return;
      }

      const client = createApiClient();
      const res = await client.POST("/api/v1/portfolios/{portfolio_id}/entries", {
        params: {
          path: { portfolio_id: activePortfolioId },
          header: { "Idempotency-Key": createIdempotencyKey("entry") },
        },
        body: entryBody,
      });
      if (!res.data) {
        const parsed = parseApiError(res.error, res.response.status);
        setError(`${parsed.code}: ${parsed.message}`);
        return;
      }
      setFeedback(`Recorded entry ${res.data.id}.`);
      loadPortfolio();
    } catch (err) {
      const parsed = parseApiError(err, 0);
      setError(`${parsed.code}: ${parsed.message}`);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="stack-lg">
      <div className="row-between">
        <div>
          <h1>Portfolio Ledger</h1>
          <p className="small muted">
            Actual manually recorded fills, separated from planned research allocations. No broker execution.
          </p>
        </div>
        <div className="row">
          <Badge label="Synthetic golden mark" tone="warning" />
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              resetDemo();
              setFeedback("Reset to canonical golden EQ-A transaction (4 units @ INR 905 + INR 10 fee).");
              loadPortfolio();
            }}
          >
            <IconRefresh size={13} />
            <span>Reset to Golden Case</span>
          </button>
        </div>
      </div>

      {valuation ? (
        <section className="grid-4" aria-label="Portfolio valuation summary">
          <div className="kpi">
            <span className="kpi-label">Market Value</span>
            <span className="kpi-value">{formatInr(valuation.market_value_inr)}</span>
            <span className="small muted">
              {entries.length === 1 && entries[0].entry.instrument_id === "EQ-A"
                ? "Mark: INR 925.00 (synthetic)"
                : "QUANT FIFO marks (synthetic)"}
            </span>
          </div>
          <div className="kpi">
            <span className="kpi-label">Invested Cost Basis</span>
            <span className="kpi-value">{formatInr(valuation.cost_basis_inr)}</span>
            <span className="small muted">Includes INR 10.00 fee</span>
          </div>
          <div className="kpi">
            <span className="kpi-label">Unrealized P&amp;L</span>
            <span
              className={`kpi-value ${
                Number(valuation.unrealized_pnl_inr) > 0
                  ? "text-pos"
                  : Number(valuation.unrealized_pnl_inr) < 0
                    ? "text-neg"
                    : ""
              }`}
            >
              {Number(valuation.unrealized_pnl_inr) > 0
                ? "▲ "
                : Number(valuation.unrealized_pnl_inr) < 0
                  ? "▼ "
                  : ""}
              {formatInr(valuation.unrealized_pnl_inr)}
            </span>
            <span className="small muted">Before exit costs</span>
          </div>
          <div className="kpi">
            <span className="kpi-label">Realized P&amp;L</span>
            <span className="kpi-value">{formatInr(valuation.realized_pnl_inr)}</span>
            <span className="small muted">As of {formatTimestamp(valuation.as_of)}</span>
          </div>
        </section>
      ) : (
        <div className="banner banner-warning" role="status">
          <strong>General portfolio valuation unavailable (CR-WEB-03)</strong>
          <span>
            {valuationNote ??
              "Only the canonical single-entry EQ-A golden fixture is valued in G0 baseline. Reset to Golden Case to inspect INR 3,700 / 3,630 / 70."}
          </span>
        </div>
      )}

      <div className="grid-2">
        <section className="card stack" aria-labelledby="record-entry-heading">
          <div>
            <h2 id="record-entry-heading">Record external transaction</h2>
            <p className="small muted">Manual ledger entry executed outside the app.</p>
          </div>
          <form onSubmit={handleRecord} className="stack" noValidate>
            <div className="grid-2">
              <div className="field">
                <label htmlFor="tx-instrument">Instrument</label>
                <select
                  id="tx-instrument"
                  className="select"
                  value={instrumentId}
                  onChange={(e) => setInstrumentId(e.target.value)}
                >
                  {DEMO_INSTRUMENTS.map((i) => (
                    <option key={i.instrument_id} value={i.instrument_id}>
                      {i.instrument_id} ({formatInr(i.latest_price_inr)})
                    </option>
                  ))}
                </select>
              </div>

              <div className="field">
                <label htmlFor="tx-kind">Side / Action</label>
                <select
                  id="tx-kind"
                  className="select"
                  value={kind}
                  onChange={(e) => setKind(e.target.value as PortfolioEntry["kind"])}
                >
                  <option value="buy">Buy</option>
                  <option value="sell">Sell</option>
                  <option value="reversal">Reversal (correction)</option>
                </select>
              </div>
            </div>

            <div className="grid-3">
              <div className="field">
                <label htmlFor="tx-qty">Quantity</label>
                <input
                  id="tx-qty"
                  className="input tabular"
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="tx-price">Price / NAV (INR)</label>
                <input
                  id="tx-price"
                  className="input tabular"
                  value={priceInr}
                  onChange={(e) => setPriceInr(e.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="tx-fees">Fees (INR)</label>
                <input
                  id="tx-fees"
                  className="input tabular"
                  value={feesInr}
                  onChange={(e) => setFeesInr(e.target.value)}
                  required
                />
              </div>
            </div>

            <div className="field">
              <label htmlFor="tx-date">Executed at (local time)</label>
              <input
                id="tx-date"
                type="datetime-local"
                className="input"
                value={executedAt}
                onChange={(e) => setExecutedAt(e.target.value)}
                required
              />
            </div>

            {error && (
              <div className="banner banner-negative" role="alert">
                <span>{error}</span>
              </div>
            )}
            {feedback && (
              <div className="banner banner-positive" role="status">
                <span>{feedback}</span>
              </div>
            )}

            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? "Recording…" : "Record Transaction"}
            </button>
          </form>
        </section>

        <section className="card stack" aria-labelledby="comparison-heading">
          <div>
            <h2 id="comparison-heading">Actual vs Planned Research</h2>
            <p className="small muted">
              Your actual fills are never overwritten by research report revisions.
            </p>
          </div>
          <div className="banner banner-info">
            <strong>Planned Golden Allocation</strong>
            <span>
              EQ-A × 4 (INR 3,600 + INR 10 fee) + EQ-D × 1 (INR 1,200 + INR 10 fee) = INR 4,820.00 · Cash left INR
              180.00.
            </span>
            <Link
              href={`/sessions/${DEMO_SESSION_ID}/runs/${DEMO_RUN_ID}`}
              className="small"
              style={{ fontWeight: 600, marginTop: 4 }}
            >
              Inspect Golden Report →
            </Link>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Metric</th>
                  <th className="num">Value</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Recorded entries</td>
                  <td className="num">{entries.length}</td>
                </tr>
                <tr>
                  <td>Golden mark (EQ-A)</td>
                  <td className="num">INR 925.00 (synthetic)</td>
                </tr>
                <tr>
                  <td>Valuation authority</td>
                  <td className="num">Backend / Fixture</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <section className="card stack" aria-labelledby="ledger-heading">
        <h2 id="ledger-heading">Recorded Transactions</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Date (IST)</th>
                <th>Instrument</th>
                <th>Kind</th>
                <th className="num">Qty</th>
                <th className="num">Price (INR)</th>
                <th className="num">Fees (INR)</th>
              </tr>
            </thead>
            <tbody>
              {entries.length === 0 ? (
                <tr>
                  <td colSpan={6} className="muted" style={{ textAlign: "center", padding: 18 }}>
                    No transactions recorded yet.
                  </td>
                </tr>
              ) : (
                entries.map((item) => (
                  <tr key={item.id}>
                    <td>{formatTimestamp(item.entry.executed_at)}</td>
                    <td>
                      <Link href={`/assets/${encodeURIComponent(item.entry.instrument_id)}`} style={{ fontWeight: 600 }}>
                        {item.entry.instrument_id}
                      </Link>
                    </td>
                    <td>
                      <Badge
                        label={item.entry.kind}
                        tone={item.entry.kind === "buy" ? "positive" : item.entry.kind === "sell" ? "negative" : "warning"}
                      />
                    </td>
                    <td className="num">{item.entry.quantity}</td>
                    <td className="num">{formatInr(item.entry.price_inr)}</td>
                    <td className="num">{formatInr(item.entry.fees_inr)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
