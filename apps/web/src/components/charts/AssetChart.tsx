"use client";

import { useEffect, useState } from "react";
import type { AssetSeries } from "@/api/client-wrapper/types";
import { formatInr, formatShortDate, formatTimestamp } from "@/lib/format";

export function AssetChart({ series }: { series: AssetSeries }) {
  const [rangeLimit, setRangeLimit] = useState<number>(0); // 0 = all
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [isCompact, setIsCompact] = useState<boolean>(false);

  useEffect(() => {
    const update = () => setIsCompact(window.innerWidth < 600);
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, []);

  const width = isCompact ? 360 : 720;
  const height = isCompact
    ? series.series_type === "candles"
      ? 268
      : 228
    : series.series_type === "candles"
      ? 290
      : 250;
  const pad = {
    top: 18,
    right: isCompact ? 10 : 20,
    bottom: 36,
    left: isCompact ? 54 : 68,
  };
  const plotW = width - pad.left - pad.right;
  const plotH =
    series.series_type === "candles"
      ? isCompact
        ? 162
        : 178
      : height - pad.top - pad.bottom;
  const volTop = pad.top + plotH + 14;
  const volH = isCompact ? 36 : 42;

  if (series.series_type === "nav") {
    const allPoints = series.nav ?? [];
    const points = rangeLimit > 0 ? allPoints.slice(-rangeLimit) : allPoints;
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
    const areaPath = `${linePath} L ${xFor(points.length - 1)} ${pad.top + plotH} L ${xFor(0)} ${pad.top + plotH} Z`;
    const activePoint = hoverIdx !== null && points[hoverIdx] ? points[hoverIdx] : points[points.length - 1];

    return (
      <div className="stack">
        <div className="row-between">
          <div className="row" style={{ gap: 10 }}>
            <span className="small muted">NAV series (line/area · never OHLC)</span>
            <span className="small tabular" style={{ fontWeight: 600 }}>
              {formatShortDate(activePoint.timestamp)}: {formatInr(activePoint.nav)}
            </span>
          </div>
          <div className="filter-pills">
            {(allPoints.length > 10
              ? [
                  { label: "All", val: 0 },
                  { label: "90 bars", val: 90 },
                  { label: "30 bars", val: 30 },
                  { label: "10 bars", val: 10 },
                ]
              : [
                  { label: "All", val: 0 },
                  { label: "3 bars", val: 3 },
                  { label: "2 bars", val: 2 },
                ]
            ).map((opt) => (
              <button
                key={opt.label}
                type="button"
                className={`filter-pill ${rangeLimit === opt.val ? "active" : ""}`}
                style={{ padding: "3px 10px", fontSize: 11.5 }}
                onClick={() => {
                  setRangeLimit(opt.val);
                  setHoverIdx(null);
                }}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="chart-frame">
          <svg
            viewBox={`0 0 ${width} ${height}`}
            className="chart-svg"
            role="img"
            aria-label={`NAV history chart for ${series.instrument_id}`}
            onMouseLeave={() => setHoverIdx(null)}
          >
            <defs>
              <linearGradient id={`nav-grad-${series.instrument_id}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.22" />
                <stop offset="100%" stopColor="var(--accent)" stopOpacity="0.01" />
              </linearGradient>
            </defs>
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
                <text x={pad.left - 10} y={yFor(tick) + 4} textAnchor="end" fontSize="11" fill="var(--text-muted)">
                  {tick.toFixed(2)}
                </text>
              </g>
            ))}
            <line
              x1={pad.left}
              y1={pad.top + plotH}
              x2={width - pad.right}
              y2={pad.top + plotH}
              stroke="var(--border-strong)"
            />
            <path d={areaPath} fill={`url(#nav-grad-${series.instrument_id})`} />
            <path d={linePath} fill="none" stroke="var(--accent)" strokeWidth="2.5" strokeLinejoin="round" />
            {hoverIdx !== null && points[hoverIdx] && (
              <line
                x1={xFor(hoverIdx)}
                y1={pad.top}
                x2={xFor(hoverIdx)}
                y2={pad.top + plotH}
                stroke="var(--border-strong)"
                strokeDasharray="4 4"
              />
            )}
            {points.map((p, i) => (
              // biome-ignore lint/a11y/useSemanticElements: SVG chart datum supports hover/focus crosshair
              <g
                key={p.timestamp}
                style={{ cursor: "crosshair" }}
                onMouseEnter={() => setHoverIdx(i)}
                onFocus={() => setHoverIdx(i)}
                role="button"
                tabIndex={0}
                aria-label={`${formatTimestamp(p.timestamp)}: NAV ${formatInr(p.nav)}`}
              >
                <circle cx={xFor(i)} cy={yFor(Number(p.nav))} r={hoverIdx === i ? 6 : 4} fill="var(--accent)" stroke="var(--bg-surface)" strokeWidth="1.5" />
                <text x={xFor(i)} y={height - 12} textAnchor="middle" fontSize="11" fill="var(--text-muted)">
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

  const allCandles = series.candles ?? [];
  const candles = rangeLimit > 0 ? allCandles.slice(-rangeLimit) : allCandles;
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
  const maxVol = Math.max(...candles.map((c) => Number(c.volume ?? 0)), 1);
  const stepX = plotW / Math.max(candles.length, 1);
  const xCenter = (i: number) => pad.left + stepX * i + stepX / 2;
  const yFor = (v: number) => pad.top + plotH - ((v - min) / span) * plotH;
  const activeCandle = hoverIdx !== null && candles[hoverIdx] ? candles[hoverIdx] : candles[candles.length - 1];

  return (
    <div className="stack">
      <div className="row-between">
        <div className="row small tabular" style={{ gap: 10 }}>
          <span style={{ fontWeight: 600 }}>{formatShortDate(activeCandle.timestamp)}</span>
          <span>O: {formatInr(activeCandle.open)}</span>
          <span>H: {formatInr(activeCandle.high)}</span>
          <span>L: {formatInr(activeCandle.low)}</span>
          <span>C: {formatInr(activeCandle.close)}</span>
          <span className="muted">
            Vol: {activeCandle.volume != null ? Number(activeCandle.volume).toLocaleString("en-IN") : "—"}
          </span>
        </div>
        <div className="filter-pills">
          {(allCandles.length > 10
            ? [
                { label: "All", val: 0 },
                { label: "90 bars", val: 90 },
                { label: "30 bars", val: 30 },
                { label: "10 bars", val: 10 },
              ]
            : [
                { label: "All", val: 0 },
                { label: "3 bars", val: 3 },
                { label: "2 bars", val: 2 },
              ]
          ).map((opt) => (
            <button
              key={opt.label}
              type="button"
              className={`filter-pill ${rangeLimit === opt.val ? "active" : ""}`}
              style={{ padding: "3px 10px", fontSize: 11.5 }}
              onClick={() => {
                setRangeLimit(opt.val);
                setHoverIdx(null);
              }}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      <div className="chart-frame">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="chart-svg"
          role="img"
          aria-label={`OHLC candlestick and volume chart for ${series.instrument_id}`}
          onMouseLeave={() => setHoverIdx(null)}
        >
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
              <text x={pad.left - 10} y={yFor(tick) + 4} textAnchor="end" fontSize="11" fill="var(--text-muted)">
                ₹{tick.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              </text>
            </g>
          ))}
          <line
            x1={pad.left}
            y1={pad.top + plotH}
            x2={width - pad.right}
            y2={pad.top + plotH}
            stroke="var(--border-strong)"
          />
          <text x={pad.left - 10} y={volTop + volH / 2 + 4} textAnchor="end" fontSize="10" fill="var(--text-muted)">
            VOL
          </text>

          {candles.map((c, i) => {
            const open = Number(c.open);
            const close = Number(c.close);
            const high = Number(c.high);
            const low = Number(c.low);
            const vol = Number(c.volume ?? 0);
            const up = close >= open;
            const color = up ? "var(--pos-fg)" : "var(--neg-fg)";
            const bodyTop = yFor(Math.max(open, close));
            const bodyHeight = Math.max(Math.abs(yFor(open) - yFor(close)), 2);
            const bodyW = Math.max(1.5, Math.min(24, stepX * 0.68));
            const volW = Math.max(1, Math.min(20, stepX * 0.56));
            const labelStride = Math.max(1, Math.ceil(candles.length / 7));
            const showDate = i === 0 || i === candles.length - 1 || i % labelStride === 0;
            const cx = xCenter(i);
            const vH = (vol / maxVol) * volH;
            return (
              // biome-ignore lint/a11y/useSemanticElements: SVG candlestick supports hover/focus crosshair
              <g
                key={c.timestamp}
                style={{ cursor: "crosshair" }}
                onMouseEnter={() => setHoverIdx(i)}
                onFocus={() => setHoverIdx(i)}
                role="button"
                tabIndex={0}
                aria-label={`${formatShortDate(c.timestamp)} Open ${open}, High ${high}, Low ${low}, Close ${close}, Volume ${vol}`}
              >
                {hoverIdx === i && (
                  <rect
                    x={cx - Math.max(stepX / 2, 2)}
                    y={pad.top}
                    width={Math.max(stepX, 4)}
                    height={volTop + volH - pad.top}
                    fill="var(--bg-subtle)"
                    opacity="0.7"
                    rx="2"
                  />
                )}
                <line x1={cx} y1={yFor(high)} x2={cx} y2={yFor(low)} stroke={color} strokeWidth={stepX < 4 ? "1" : "1.6"} />
                <rect
                  x={cx - bodyW / 2}
                  y={bodyTop}
                  width={bodyW}
                  height={bodyHeight}
                  fill={up ? color : "var(--bg-surface)"}
                  stroke={color}
                  strokeWidth={stepX < 4 ? "0.75" : "1.5"}
                  rx={stepX < 6 ? "0.5" : "2"}
                />
                <rect
                  x={cx - volW / 2}
                  y={volTop + volH - vH}
                  width={volW}
                  height={Math.max(vH, 1.5)}
                  fill={color}
                  opacity="0.32"
                  rx="1"
                />
                {showDate && (
                  <text x={cx} y={height - 10} textAnchor="middle" fontSize="11" fill="var(--text-muted)">
                    {formatShortDate(c.timestamp)}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
        <p className="small muted" style={{ marginTop: 6 }}>
          Filled body = Close &ge; Open (up) · Hollow body = Close &lt; Open (down). Volume shown below.
        </p>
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
                <td className="num">
                  {c.volume != null ? Number(c.volume).toLocaleString("en-IN") : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
