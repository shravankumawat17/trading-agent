"use client";

import Link from "next/link";
import { IconTrendingDown, IconTrendingUp } from "@/components/ui/Icons";
import { formatInr } from "@/lib/format";
import { usePaginatedInstruments } from "@/lib/use-instruments";
import { useWorkspace } from "@/lib/workspace-context";

const BENCHMARK_PULSE = [
  { id: "NIFTY50", symbol: "NIFTY 50", price: 23842.65, changePct: 0.48, href: "/workspace" },
  { id: "SENSEX", symbol: "SENSEX", price: 78694.1, changePct: 0.41, href: "/workspace" },
];

export function MarketTickerBar() {
  const { mode, connectionState } = useWorkspace();
  const { items, loading } = usePaginatedInstruments({
    page: 1,
    pageSize: 10,
    withQuotes: true,
  });

  const statusLabel =
    connectionState === "connected_live"
      ? "LIVE"
      : connectionState === "connected_fixture"
        ? "FIXTURE FEED"
        : connectionState === "auth_required"
          ? "AUTH REQUIRED"
          : "DEMO · SYNTHETIC";

  const statusTone =
    connectionState === "connected_live"
      ? "live"
      : connectionState === "auth_required"
        ? "warn"
        : "demo";

  const tickerStocks = items
    .filter((item) => item.latest_price_inr !== null && item.latest_price_inr !== undefined && item.latest_price_inr !== "")
    .slice(0, 8)
    .map((item) => {
      const sym = item.symbol || item.instrument_id.replace(/^eq:NSE:/i, "");
      const isUp = item.change_dir !== "down";
      return {
        id: item.instrument_id,
        symbol: sym,
        price: Number(item.latest_price_inr),
        changeLabel: item.change_label || "0.00%",
        isUp,
        href: `/assets/${encodeURIComponent(item.instrument_id)}`,
      };
    });

  const displayItems =
    tickerStocks.length > 0
      ? tickerStocks
      : mode === "demo"
        ? BENCHMARK_PULSE.map((b) => ({
            id: b.id,
            symbol: b.symbol,
            price: b.price,
            changeLabel: `+${b.changePct.toFixed(2)}%`,
            isUp: b.changePct >= 0,
            href: b.href,
          }))
        : [];

  return (
    <section className="market-strip" aria-label="Live market ticker">
      <div className="market-strip-inner">
        <div className="market-strip-left">
          <span className={`market-strip-status ${statusTone}`}>
            <span className="market-strip-dot" aria-hidden="true" />
            <span>{statusLabel}</span>
          </span>

          <div className="market-strip-track">
            {loading && displayItems.length === 0 ? (
              <span className="small muted">Loading market quotes…</span>
            ) : (
              displayItems.map((item) => {
                return (
                  <Link
                    key={item.id}
                    href={item.href}
                    className="market-strip-item"
                  >
                    <strong className="market-strip-sym">{item.symbol}</strong>
                    <span className="market-strip-price tabular">
                      {formatInr(item.price)}
                    </span>
                    <span className={`market-strip-delta tabular ${item.isUp ? "up" : "down"}`}>
                      {item.isUp ? <IconTrendingUp size={11} /> : <IconTrendingDown size={11} />}
                      <span>{item.changeLabel}</span>
                    </span>
                  </Link>
                );
              })
            )}
          </div>
        </div>

        <div className="market-strip-right">
          <Link href="/workspace" className="market-strip-action">
            Market Pulse →
          </Link>
        </div>
      </div>
    </section>
  );
}
