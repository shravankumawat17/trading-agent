"use client";

import type { AssetSeries } from "@/api/client-wrapper/types";
import { formatInr, formatShortDate, formatTimestamp } from "@/lib/format";

export function AssetChart({ series }: { series: AssetSeries }) {
  const width = 680;
  const height = 260;
  const pad = { top: 20, right: 20, bottom: 38, left: 68 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  if (series.series_type === "nav") {
    const points = series.nav ?? [];
    if (points.length === 0) {
      return (
        <div className="banner banner-info">
          <strong>No NAV observations available</strong>
          <span>Mutual fund and commodity fund series render NAV only and never fabricate OHLC candles.</span>
        </div>
      );
    }
    const values = points.map((p) => Number(p.nav));
    const min = Math.min(...values);
    const max = Math.max(...values);
    const span = Math.max(max - min, 1);
    const xFor = (i: number) => pad.left + (points.length === 1 ? plotW / 2 : (i / (points.length - 1)) * plotW);
    const yFor = (v: number) => pad.top + plotH - ((v - min) / span) * plotH;
    const linePath = points.map((p, i) => `${i === 0 ? "M" : "L"} ${xFor(i)} ${yFor(Number(p.nav))}`).join(" ");

    return (
      <div className="stack">
        <div className="chart-frame">
          <svg
            viewBox={`0 0 ${width} ${height}`}
            className="chart-svg"
            role="img"
            aria-label={`NAV history chart for ${series.instrument_id}`}
          >
            <line x1={pad.left} y1={pad.top} x2={pad.left} y2={pad.top + plotH} stroke="var(--border-strong)" />
            <line
              x1={pad.left}
              y1={pad.top + plotH}
              x2={width - pad.right}
              y2={pad.top + plotH}
              stroke="var(--border-strong)"
            />
            {[min, min + span / 2, max].map((tick) => (
              <g key={tick}>
                <line
                  x1={pad.left}
                  y1={yFor(tick)}
                  x2={width - pad.right}
                  y2={yFor(tick)}
                  stroke="var(--border)"
                  strokeDasharray="3 3"
                />
                <text x={pad.left - 8} y={yFor(tick) + 4} textAnchor="end" fontSize="11" fill="var(--text-muted)">
                  {tick.toFixed(2)}
                </text>
              </g>
            ))}
            <path d={linePath} fill="none" stroke="var(--accent)" strokeWidth="2.5" />
            {points.map((p, i) => (
              <g key={p.timestamp}>
                <circle cx={xFor(i)} cy={yFor(Number(p.nav))} r="4" fill="var(--accent)" />
                <text
                  x={xFor(i)}
                  y={height - 12}
                  textAnchor="middle"
                  fontSize="11"
                  fill="var(--text-muted)"
                >
                  {formatShortDate(p.timestamp)}
                </text>
              </g>
            ))}
          </svg>
        </div>

        <div className="table-wrap">
          <table>
            <caption className="sr-only">NAV data table for {series.instrument_id}</caption>
            <thead>
              <tr>
                <th>Timestamp (IST)</th>
                <th className="num">NAV (INR)</th>
              </tr>
            </thead>
            <tbody>
              {points.map((p) => (
                <tr key={p.timestamp}>
                  <td>{formatTimestamp(p.timestamp)}</td>
                  <td className="num">{formatInr(p.nav)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  const candles = series.candles ?? [];
  if (candles.length === 0) {
    return (
      <div className="banner banner-info">
        <strong>No OHLC observations available</strong>
        <span>Missing intervals are kept explicit rather than zero-filled.</span>
      </div>
    );
  }

  const lows = candles.map((c) => Number(c.low));
  const highs = candles.map((c) => Number(c.high));
  const min = Math.min(...lows);
  const max = Math.max(...highs);
  const span = Math.max(max - min, 1);
  const stepX = plotW / Math.max(candles.length, 1);
  const xCenter = (i: number) => pad.left + stepX * i + stepX / 2;
  const yFor = (v: number) => pad.top + plotH - ((v - min) / span) * plotH;

  return (
    <div className="stack">
      <div className="chart-frame">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="chart-svg"
          role="img"
          aria-label={`OHLC candlestick chart for ${series.instrument_id}`}
        >
          <line x1={pad.left} y1={pad.top} x2={pad.left} y2={pad.top + plotH} stroke="var(--border-strong)" />
          <line
            x1={pad.left}
            y1={pad.top + plotH}
            x2={width - pad.right}
            y2={pad.top + plotH}
            stroke="var(--border-strong)"
          />
          {[min, min + span / 2, max].map((tick) => (
            <g key={tick}>
              <line
                x1={pad.left}
                y1={yFor(tick)}
                x2={width - pad.right}
                y2={yFor(tick)}
                stroke="var(--border)"
                strokeDasharray="3 3"
              />
              <text x={pad.left - 8} y={yFor(tick) + 4} textAnchor="end" fontSize="11" fill="var(--text-muted)">
                {tick.toFixed(2)}
              </text>
            </g>
          ))}
          {candles.map((c, i) => {
            const open = Number(c.open);
            const close = Number(c.close);
            const high = Number(c.high);
            const low = Number(c.low);
            const up = close >= open;
            const color = up ? "var(--pos-fg)" : "var(--neg-fg)";
            const bodyTop = yFor(Math.max(open, close));
            const bodyHeight = Math.max(Math.abs(yFor(open) - yFor(close)), 4);
            const cx = xCenter(i);
            return (
              <g key={c.timestamp}>
                <line x1={cx} y1={yFor(high)} x2={cx} y2={yFor(low)} stroke={color} strokeWidth="2" />
                <rect x={cx - 12} y={bodyTop} width="24" height={bodyHeight} fill={color} rx="2" />
                <text x={cx} y={height - 12} textAnchor="middle" fontSize="11" fill="var(--text-muted)">
                  {formatShortDate(c.timestamp)}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      <div className="table-wrap">
        <table>
          <caption className="sr-only">OHLCV data table for {series.instrument_id}</caption>
          <thead>
            <tr>
              <th>Timestamp (IST)</th>
              <th className="num">Open</th>
              <th className="num">High</th>
              <th className="num">Low</th>
              <th className="num">Close</th>
              <th className="num">Volume</th>
            </tr>
          </thead>
          <tbody>
            {candles.map((c) => (
              <tr key={c.timestamp}>
                <td>{formatTimestamp(c.timestamp)}</td>
                <td className="num">{formatInr(c.open)}</td>
                <td className="num">{formatInr(c.high)}</td>
                <td className="num">{formatInr(c.low)}</td>
                <td className="num">{formatInr(c.close)}</td>
                <td className="num">{c.volume ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
