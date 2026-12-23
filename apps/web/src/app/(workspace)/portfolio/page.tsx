"use client";

import { useCallback, useEffect, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { createIdempotencyKey, parseApiError } from "@/api/client-wrapper/errors";
import type { EntryResult, Portfolio, PortfolioEntry, PortfolioValuation } from "@/api/client-wrapper/types";
import { Badge } from "@/components/ui/Badge";
import { formatInr, formatTimestamp } from "@/lib/format";

export default function PortfolioPage() {
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [portfolioTitle, setPortfolioTitle] = useState("Private INR Portfolio");
  const [timeline, setTimeline] = useState<EntryResult[]>([]);
  const [valuation, setValuation] = useState<PortfolioValuation | null>(null);
  const [summaryNotice, setSummaryNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Entry form defaults to the documented G0 golden fixture example
  const [instrumentId, setInstrumentId] = useState("EQ-A");
  const [kind, setKind] = useState<PortfolioEntry["kind"]>("buy");
  const [quantity, setQuantity] = useState("4");
  const [priceInr, setPriceInr] = useState("905");
  const [feesInr, setFeesInr] = useState("10");
  const [executedAt, setExecutedAt] = useState("2026-12-21T09:00:00Z");
  const [originalEntryId, setOriginalEntryId] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const refreshPortfolio = useCallback(async (portfolioId: string) => {
    const client = createApiClient();
    const [tlRes, sumRes] = await Promise.all([
      client.GET("/api/v1/portfolios/{portfolio_id}/timeline", {
        params: { path: { portfolio_id: portfolioId } },
      }),
      client.GET("/api/v1/portfolios/{portfolio_id}/summary", {
        params: { path: { portfolio_id: portfolioId } },
      }),
    ]);

    if (tlRes.data) setTimeline(tlRes.data);
    if (sumRes.data) {
      setValuation(sumRes.data);
      setSummaryNotice(null);
    } else {
      setValuation(null);
      const parsed = parseApiError(sumRes.error, sumRes.response?.status ?? 0);
      setSummaryNotice(`${parsed.code}: ${parsed.message}`);
    }
  }, []);

  useEffect(() => {
    const savedId = window.localStorage.getItem("ira-active-portfolio-id");
    const savedTitle = window.localStorage.getItem("ira-active-portfolio-title");
    if (savedId && savedTitle) {
      setPortfolio({ id: savedId, title: savedTitle });
      refreshPortfolio(savedId);
    }
  }, [refreshPortfolio]);

  const handleCreatePortfolio = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    const client = createApiClient();
    const res = await client.POST("/api/v1/portfolios", {
      body: { title: portfolioTitle.trim() || "Private INR Portfolio" },
    });
    if (!res.data) {
      const parsed = parseApiError(res.error, res.response?.status ?? 0);
      setError(`${parsed.code}: ${parsed.message}`);
      return;
    }
    setPortfolio(res.data);
    window.localStorage.setItem("ira-active-portfolio-id", res.data.id);
    window.localStorage.setItem("ira-active-portfolio-title", res.data.title);
    setTimeline([]);
    setValuation(null);
    setSummaryNotice("Record an actual fill to request backend valuation.");
  };

  const handleAddEntry = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!portfolio) return;
    setError(null);
    setSubmitting(true);
    try {
      const client = createApiClient();
      const body: PortfolioEntry = {
        instrument_id: instrumentId.trim(),
        kind,
        quantity: kind === "fee" || kind === "dividend" ? null : quantity.trim(),
        price_inr: priceInr.trim(),
        fees_inr: feesInr.trim() || "0",
        executed_at: executedAt.trim(),
        original_entry_id: originalEntryId.trim() || null,
      };
      const res = await client.POST("/api/v1/portfolios/{portfolio_id}/entries", {
        params: {
          path: { portfolio_id: portfolio.id },
          header: { "Idempotency-Key": createIdempotencyKey("entry") },
        },
        body,
      });
      if (!res.data) {
        const parsed = parseApiError(res.error, res.response?.status ?? 0);
        setError(`${parsed.code}: ${parsed.message}`);
        return;
      }
      await refreshPortfolio(portfolio.id);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="stack">
      <div className="row-between">
        <div>
          <h1>Portfolio Ledger</h1>
          <p className="muted">
            Record actual external executions separately from research suggestions. All valuations come from the backend.
          </p>
        </div>
        <Badge label="Manual Recording Only" tone="neutral" />
      </div>

      {error && (
        <div className="banner banner-negative" role="alert">
          <strong>Portfolio request failed</strong>
          <span>{error}</span>
        </div>
      )}

      {!portfolio ? (
        <section className="card stack">
          <h2>Create Portfolio</h2>
          <form className="row" onSubmit={handleCreatePortfolio}>
            <label htmlFor="portfolio-title" className="sr-only">
              Portfolio Title
            </label>
            <input
              id="portfolio-title"
              className="input"
              style={{ flex: 1, minWidth: 220 }}
              value={portfolioTitle}
              onChange={(e) => setPortfolioTitle(e.target.value)}
            />
            <button type="submit" className="btn btn-primary">
              Create Portfolio
            </button>
          </form>
        </section>
      ) : (
        <>
          <div className="row-between card">
            <div>
              <h2>{portfolio.title}</h2>
              <span className="small muted mono">ID: {portfolio.id}</span>
            </div>
            <div className="row">
              <button type="button" className="btn btn-sm" onClick={() => refreshPortfolio(portfolio.id)}>
                Refresh Valuation
              </button>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  setPortfolio(null);
                  setTimeline([]);
                  setValuation(null);
                  window.localStorage.removeItem("ira-active-portfolio-id");
                  window.localStorage.removeItem("ira-active-portfolio-title");
                }}
              >
                New Portfolio
              </button>
            </div>
          </div>

          {valuation ? (
            <div className="grid-4">
              <div className="kpi">
                <span className="kpi-label">Market Value</span>
                <span className="kpi-value">{formatInr(valuation.market_value_inr)}</span>
              </div>
              <div className="kpi">
                <span className="kpi-label">Cost Basis</span>
                <span className="kpi-value">{formatInr(valuation.cost_basis_inr)}</span>
              </div>
              <div className="kpi">
                <span className="kpi-label">Unrealized P&amp;L</span>
                <span className="kpi-value">{formatInr(valuation.unrealized_pnl_inr)}</span>
              </div>
              <div className="kpi">
                <span className="kpi-label">Realized P&amp;L</span>
                <span className="kpi-value">{formatInr(valuation.realized_pnl_inr)}</span>
              </div>
            </div>
          ) : (
            summaryNotice && (
              <div className="banner banner-info">
                <strong>Backend valuation unavailable</strong>
                <span>{summaryNotice}</span>
              </div>
            )
          )}

          <section className="card stack" aria-labelledby="record-entry-heading">
            <h2 id="record-entry-heading">Record Actual Transaction</h2>
            <p className="small muted">
              Default values match the documented synthetic golden case (EQ-A × 4 at INR 905 + INR 10 fee → MV INR
              3,700 / unrealized P&amp;L INR 70).
            </p>
            <form className="stack" onSubmit={handleAddEntry}>
              <div className="grid-3">
                <div className="field">
                  <label htmlFor="entry-instrument">Instrument ID</label>
                  <input
                    id="entry-instrument"
                    className="input mono"
                    value={instrumentId}
                    onChange={(e) => setInstrumentId(e.target.value)}
                    required
                  />
                </div>
                <div className="field">
                  <label htmlFor="entry-kind">Entry Kind</label>
                  <select
                    id="entry-kind"
                    className="select"
                    value={kind}
                    onChange={(e) => setKind(e.target.value as PortfolioEntry["kind"])}
                  >
                    <option value="buy">Buy</option>
                    <option value="sell">Sell</option>
                    <option value="dividend">Dividend</option>
                    <option value="fee">Fee</option>
                    <option value="reversal">Reversal</option>
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="entry-qty">Quantity</label>
                  <input
                    id="entry-qty"
                    className="input tabular"
                    value={quantity}
                    onChange={(e) => setQuantity(e.target.value)}
                    disabled={kind === "fee" || kind === "dividend"}
                  />
                </div>
              </div>
              <div className="grid-3">
                <div className="field">
                  <label htmlFor="entry-price">Price / NAV (INR)</label>
                  <input
                    id="entry-price"
                    className="input tabular"
                    value={priceInr}
                    onChange={(e) => setPriceInr(e.target.value)}
                    required
                  />
                </div>
                <div className="field">
                  <label htmlFor="entry-fees">Fees / Charges (INR)</label>
                  <input
                    id="entry-fees"
                    className="input tabular"
                    value={feesInr}
                    onChange={(e) => setFeesInr(e.target.value)}
                  />
                </div>
                <div className="field">
                  <label htmlFor="entry-date">Executed At (ISO UTC)</label>
                  <input
                    id="entry-date"
                    className="input mono"
                    value={executedAt}
                    onChange={(e) => setExecutedAt(e.target.value)}
                    required
                  />
                </div>
              </div>
              <div className="row-between">
                <div className="field" style={{ minWidth: 260 }}>
                  <label htmlFor="original-entry">Original Entry ID (for reversals)</label>
                  <input
                    id="original-entry"
                    className="input mono"
                    placeholder="Optional"
                    value={originalEntryId}
                    onChange={(e) => setOriginalEntryId(e.target.value)}
                  />
                </div>
                <button type="submit" className="btn btn-primary" disabled={submitting}>
                  {submitting ? "Recording..." : "Record Entry"}
                </button>
              </div>
            </form>
          </section>

          <section className="card stack">
            <h2>Recorded Transactions</h2>
            <div className="table-wrap">
              <table>
                <caption className="sr-only">Recorded portfolio transactions</caption>
                <thead>
                  <tr>
                    <th>Instrument</th>
                    <th>Kind</th>
                    <th className="num">Qty</th>
                    <th className="num">Price (INR)</th>
                    <th className="num">Fees (INR)</th>
                    <th>Executed (IST)</th>
                  </tr>
                </thead>
                <tbody>
                  {timeline.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="muted">
                        No transactions recorded yet.
                      </td>
                    </tr>
                  ) : (
                    timeline.map((item) => (
                      <tr key={item.id}>
                        <td className="mono">{item.entry.instrument_id}</td>
                        <td>{item.entry.kind}</td>
                        <td className="num">{item.entry.quantity ?? "—"}</td>
                        <td className="num">{formatInr(item.entry.price_inr)}</td>
                        <td className="num">{formatInr(item.entry.fees_inr)}</td>
                        <td>{formatTimestamp(item.entry.executed_at)}</td>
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
