"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { createIdempotencyKey, parseApiError } from "@/api/client-wrapper/errors";
import type { EntryResult, PortfolioEntry, PortfolioValuation } from "@/api/client-wrapper/types";
import { Badge } from "@/components/ui/Badge";
import { IconRefresh } from "@/components/ui/Icons";
import { demoAdapter } from "@/lib/demo-adapter";
import { DEMO_PORTFOLIO_ID, DEMO_RUN_ID, DEMO_SESSION_ID } from "@/lib/demo-fixtures";
import { formatInr, formatTimestamp } from "@/lib/format";
import { useWorkspace } from "@/lib/workspace-context";
import { useInstrumentsState } from "@/lib/use-instruments";

function currentLocalDatetime(): string {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 16);
}

export default function PortfolioPage() {
  const { mode, health, resetDemo } = useWorkspace();
  const { items: instruments } = useInstrumentsState();
  const [entries, setEntries] = useState<EntryResult[]>([]);
  const [valuation, setValuation] = useState<PortfolioValuation | null>(null);
  const [valuationNote, setValuationNote] = useState<string | null>(null);
  const [portfoliosList, setPortfoliosList] = useState<Array<{ id: string; title: string }>>([]);
  const [activePortfolioId, setActivePortfolioId] = useState<string>("");
  const [portfolioLoading, setPortfolioLoading] = useState(true);
  const [instrumentId, setInstrumentId] = useState("");
  const [kind, setKind] = useState<PortfolioEntry["kind"]>("buy");
  const [quantity, setQuantity] = useState("");
  const [priceInr, setPriceInr] = useState("");
  const [feesInr, setFeesInr] = useState("");
  const [executedAt, setExecutedAt] = useState(currentLocalDatetime);
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (mode === "demo") {
      setActivePortfolioId(DEMO_PORTFOLIO_ID);
      setInstrumentId("EQ-A");
      setQuantity("4");
      setPriceInr("905");
      setFeesInr("10");
      setExecutedAt("2026-12-21T09:00");
    } else if (mode === "live") {
      setQuantity("");
      setPriceInr("");
      setFeesInr("");
      setExecutedAt(currentLocalDatetime());
    }
  }, [mode]);

  const loadPortfolio = useCallback(async () => {
    setError(null);
    if (mode === "checking") {
      setPortfolioLoading(true);
      return;
    }
    if (mode === "demo") {
      setEntries(demoAdapter.getEntries());
      const res = demoAdapter.getPortfolioValuation();
      setValuation(res.valuation);
      setValuationNote(res.note ?? null);
      setPortfolioLoading(false);
      return;
    }

    setPortfolioLoading(true);
    const client = createApiClient();
    try {
      let pid = activePortfolioId;
      const pListRes = await fetch("/api/v1/portfolios", { cache: "no-store" });
      if (pListRes.ok) {
        const pData = (await pListRes.json()) as { items?: Array<{ id: string; title: string }> };
        const list = pData.items ?? [];
        setPortfoliosList(list);
        if (list.length > 0) {
          if (!pid || !list.some((p) => p.id === pid)) {
            pid = list[0].id;
            setActivePortfolioId(pid);
          }
        } else {
          setActivePortfolioId("");
          setEntries([]);
          setValuation(null);
          setValuationNote("No portfolio created yet. Create a portfolio first to start recording external fills.");
          return;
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
    } finally {
      setPortfolioLoading(false);
    }
  }, [mode, activePortfolioId]);

  useEffect(() => {
    loadPortfolio();
  }, [loadPortfolio]);

  const handleRecord = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    setError(null);

    if (mode !== "demo" && !activePortfolioId) {
      setError("Create or select a portfolio before recording a transaction.");
      return;
    }
    if (!instrumentId.trim()) {
      setError("Select a valid instrument ID before recording a transaction.");
      return;
    }
    if (!/^\d+(\.\d{1,4})?$/.test(quantity.trim()) || Number(quantity) <= 0) {
      setError("Quantity must be a positive decimal number.");
      return;
    }
    if (!/^\d+(\.\d{1,2})?$/.test(priceInr.trim()) || Number(priceInr) <= 0) {
      setError("Execution price must be a positive INR amount.");
      return;
    }
    const cleanFees = feesInr.trim() === "" ? "0" : feesInr.trim();
    if (!/^\d+(\.\d{1,2})?$/.test(cleanFees) || Number(cleanFees) < 0) {
      setError("Fees must be a non-negative INR amount.");
      return;
    }

    const entryBody: PortfolioEntry = {
      instrument_id: instrumentId.trim(),
      kind,
      quantity: quantity.trim(),
      price_inr: priceInr.trim(),
      fees_inr: cleanFees,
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
      <div className="page-header">
        <div className="page-header-copy">
          <h1>Portfolio Ledger</h1>
          <p className="small muted">
            Actual manually recorded fills, separated from planned research allocations. No broker execution.
          </p>
        </div>
        <div className="page-actions">
          <Badge
            label={
              valuation?.synthetic === false
                ? "Live Upstox marks"
                : mode === "demo"
                  ? "Synthetic golden mark"
                  : health?.persistence === "postgresql"
                    ? "PostgreSQL marks (synthetic)"
                    : valuation
                      ? "Fixture API marks (synthetic)"
                      : "Marks unavailable"
            }
            tone={valuation?.synthetic === false ? "positive" : valuation ? "info" : "neutral"}
          />
          {mode !== "demo" && portfoliosList.length > 0 && (
            <select
              aria-label="Active portfolio"
              className="select"
              style={{ width: "auto", minWidth: 160, height: 32 }}
              value={activePortfolioId}
              onChange={(e) => setActivePortfolioId(e.target.value)}
            >
              {portfoliosList.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title}
                </option>
              ))}
            </select>
          )}
          {mode !== "demo" && activePortfolioId && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={async () => {
                setError(null);
                try {
                  const response = await fetch("/api/v1/portfolios", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ title: `Portfolio ${portfoliosList.length + 1}` }),
                  });
                  if (!response.ok) throw new Error(`HTTP ${response.status}`);
                  const result = (await response.json()) as { id: string };
                  setActivePortfolioId(result.id);
                  setFeedback("Portfolio created.");
                  await loadPortfolio();
                } catch {
                  setError("Could not create portfolio.");
                }
              }}
            >
              New portfolio
            </button>
          )}
          {mode === "demo" && (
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
          )}
        </div>
      </div>

      {mode === "checking" || portfolioLoading ? (
        <div className="banner banner-info" role="status">
          <strong>Loading portfolio ledger…</strong>
          <span>Checking recorded transactions and latest valuation marks.</span>
        </div>
      ) : mode !== "demo" && !activePortfolioId ? (
        <section className="card stack" style={{ maxWidth: 540, padding: 24 }} aria-label="Create your first portfolio">
          <h2 style={{ fontSize: 18 }}>Create a portfolio to track manual fills</h2>
          <p className="small muted">
            RupeeLens keeps your executed trades separate from AI research. Create a private portfolio first, then record buys, sells, or corrections.
          </p>
          {error && (
            <div className="banner banner-negative" role="alert">
              <span>{error}</span>
            </div>
          )}
          <div>
            <button
              type="button"
              className="btn btn-primary"
              onClick={async () => {
                setError(null);
                try {
                  const response = await fetch("/api/v1/portfolios", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ title: "Portfolio 1" }),
                  });
                  if (!response.ok) throw new Error(`HTTP ${response.status}`);
                  const result = (await response.json()) as { id: string };
                  setActivePortfolioId(result.id);
                  setFeedback("Portfolio created.");
                  await loadPortfolio();
                } catch {
                  setError("Could not create portfolio.");
                }
              }}
            >
              Create portfolio
            </button>
          </div>
        </section>
      ) : (
      <>
      {valuation ? (
        <section className="grid-4" aria-label="Portfolio valuation summary">
          <div className="kpi">
            <span className="kpi-label">Market Value</span>
            <span className="kpi-value">{formatInr(valuation.market_value_inr)}</span>
            <span className="small muted">
              {valuation.synthetic === false ? "Latest available mark × units" : "Synthetic fixture mark × units"}
            </span>
          </div>
          <div className="kpi">
            <span className="kpi-label">Cost Basis</span>
            <span className="kpi-value">{formatInr(valuation.cost_basis_inr)}</span>
            <span className="small muted">What you paid including recorded fees</span>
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
            <span className="small muted">Paper gain/loss before exit costs</span>
          </div>
          <div className="kpi">
            <span className="kpi-label">Realized P&amp;L</span>
            <span className="kpi-value">{formatInr(valuation.realized_pnl_inr)}</span>
            <span className="small muted">Closed trades · {formatTimestamp(valuation.as_of)}</span>
          </div>
        </section>
      ) : (
        <div className="banner banner-warning" role="status">
          <strong>{mode === "live" ? "Portfolio valuation unavailable" : "Synthetic golden fixture baseline"}</strong>
          <span>
            {valuationNote ??
              (mode === "live"
                ? "Valuation requires fresh dated provider marks for all open ledger positions. Missing or stale marks are never replaced with invented values."
                : "Only the canonical single-entry EQ-A golden fixture is valued offline. Reset to Golden Case to inspect INR 3,700 / 3,630 / 70.")}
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
            <fieldset
              disabled={mode !== "demo" && !activePortfolioId}
              style={{ border: "none", padding: 0, margin: 0, display: "flex", flexDirection: "column", gap: 14 }}
            >
            <div className="grid-2">
              <div className="field">
                <label htmlFor="tx-instrument">Instrument</label>
                {mode === "live" && health?.data_provider === "upstox" ? (
                  <>
                    <input
                      id="tx-instrument"
                      list="tx-instrument-options"
                      className="input mono"
                      value={instrumentId}
                      onChange={(e) => setInstrumentId(e.target.value)}
                      placeholder="eq:NSE:INE002A01018"
                      required
                    />
                    <datalist id="tx-instrument-options">
                      {instruments.slice(0, 300).map((i) => (
                        <option key={i.instrument_id} value={i.instrument_id}>
                          {i.name}
                        </option>
                      ))}
                    </datalist>
                  </>
                ) : (
                  <select
                    id="tx-instrument"
                    className="select"
                    value={instrumentId}
                    onChange={(e) => setInstrumentId(e.target.value)}
                  >
                    <option value="">Select an instrument</option>
                    {instruments.map((i) => (
                      <option key={i.instrument_id} value={i.instrument_id}>
                        {i.instrument_id} ({formatInr(i.latest_price_inr)})
                      </option>
                    ))}
                  </select>
                )}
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
                  inputMode="decimal"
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
                  inputMode="decimal"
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
                  inputMode="decimal"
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

            <div className="row" style={{ justifyContent: "flex-end", paddingTop: 4 }}>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Recording…" : "Record Transaction"}
              </button>
            </div>
            </fieldset>
          </form>
        </section>

        <section className="card stack" aria-labelledby="comparison-heading">
          <div>
            <h2 id="comparison-heading">Actual vs Planned Research</h2>
            <p className="small muted">
              Your actual fills are never overwritten by research report revisions.
            </p>
          </div>
          {mode === "demo" ? <div className="banner banner-info">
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
          </div> : <p className="small muted">Recorded transactions are valued using dated provider marks. Open the associated research session to compare its allocation.</p>}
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
                {mode === "demo" && <tr>
                  <td>Golden mark (EQ-A)</td>
                  <td className="num">INR 925.00 (synthetic)</td>
                </tr>}
                <tr>
                  <td>Valuation authority</td>
                  <td className="num">{valuation?.synthetic === false ? "Backend / Provider" : "Backend / Synthetic"}</td>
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
      </>
      )}
    </div>
  );
}
