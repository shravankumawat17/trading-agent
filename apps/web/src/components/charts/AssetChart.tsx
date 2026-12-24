"use client";

import {
  AreaSeries,
  CandlestickSeries,
  ColorType,
  HistogramSeries,
  LineSeries,
  type IChartApi,
  type UTCTimestamp,
  createChart,
} from "lightweight-charts";
import { useEffect, useMemo, useRef, useState } from "react";
import type { AssetSeries } from "@/api/client-wrapper/types";
import { formatInr, formatShortDate, formatTimestamp } from "@/lib/format";

type ChartStyle = "candles" | "line";

function toUtcSeconds(iso: string): UTCTimestamp | null {
  const ms = Date.parse(iso);
  if (!Number.isFinite(ms)) return null;
  return Math.floor(ms / 1000) as UTCTimestamp;
}

export function AssetChart({ series }: { series: AssetSeries }) {
  const isNav = series.series_type === "nav";
  const [chartStyle, setChartStyle] = useState<ChartStyle>("candles");
  const [rangeLimit, setRangeLimit] = useState<number>(0);
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [showTable, setShowTable] = useState<boolean>(false);
  const [isDark, setIsDark] = useState<boolean>(false);
  const containerRef = useRef<HTMLDivElement>(null);

  const rawPoints = useMemo(() => {
    if (isNav) {
      return (series.nav ?? [])
        .map((p) => ({
          timestamp: p.timestamp,
          time: toUtcSeconds(p.timestamp),
          nav: Number(p.nav),
        }))
        .filter((p): p is { timestamp: string; time: UTCTimestamp; nav: number } => p.time !== null && Number.isFinite(p.nav))
        .sort((a, b) => a.time - b.time);
    }
    return (series.candles ?? [])
      .map((c) => ({
        timestamp: c.timestamp,
        time: toUtcSeconds(c.timestamp),
        open: Number(c.open),
        high: Number(c.high),
        low: Number(c.low),
        close: Number(c.close),
        volume: c.volume != null ? Number(c.volume) : null,
      }))
      .filter(
        (c): c is { timestamp: string; time: UTCTimestamp; open: number; high: number; low: number; close: number; volume: number | null } =>
          c.time !== null &&
          Number.isFinite(c.open) &&
          Number.isFinite(c.high) &&
          Number.isFinite(c.low) &&
          Number.isFinite(c.close),
      )
      .sort((a, b) => a.time - b.time);
  }, [isNav, series.candles, series.nav]);

  // Deduplicate identical timestamps (keep latest) to satisfy Lightweight Charts ascending unique time invariant
  const uniquePoints = useMemo(() => {
    const map = new Map<number, (typeof rawPoints)[number]>();
    for (const pt of rawPoints) {
      map.set(pt.time, pt);
    }
    return Array.from(map.values());
  }, [rawPoints]);

  const visiblePoints = useMemo(
    () => (rangeLimit > 0 ? uniquePoints.slice(-rangeLimit) : uniquePoints),
    [rangeLimit, uniquePoints],
  );

  useEffect(() => {
    const checkTheme = () => {
      setIsDark(document.documentElement.getAttribute("data-theme") === "dark");
    };
    checkTheme();
    const observer = new MutationObserver(checkTheme);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || visiblePoints.length === 0) return;

    const chartHeight = window.innerWidth < 600 ? 250 : 330;
    const textColor = isDark ? "#a9aec2" : "#524e6b";
    const gridColor = isDark ? "rgba(255, 255, 255, 0.06)" : "rgba(13, 11, 24, 0.06)";
    const borderColor = isDark ? "#232536" : "#e2dff0";
    const upColor = isDark ? "#34d399" : "#057a55";
    const downColor = isDark ? "#fb7185" : "#be123c";
    const accentColor = isDark ? "#8b5cf6" : "#7c3aed";

    let chart: IChartApi | null = null;
    try {
      chart = createChart(el, {
        width: el.clientWidth || 640,
        height: chartHeight,
        layout: {
          background: { type: ColorType.Solid, color: "transparent" },
          textColor,
          fontFamily: "var(--font-sans-family), system-ui, sans-serif",
          fontSize: 11,
          attributionLogo: false,
        },
        grid: {
          vertLines: { color: gridColor },
          horzLines: { color: gridColor },
        },
        rightPriceScale: {
          borderColor,
          scaleMargins: { top: 0.1, bottom: isNav ? 0.1 : 0.24 },
        },
        timeScale: {
          borderColor,
          timeVisible: false,
          rightOffset: 2,
          fixLeftEdge: true,
          fixRightEdge: true,
        },
        crosshair: {
          vertLine: { labelVisible: true },
          horzLine: { labelVisible: true },
        },
        localization: {
          priceFormatter: (price: number) => `₹${price.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`,
        },
      });

      const timeToIndex = new Map<number, number>();
      for (const [idx, pt] of visiblePoints.entries()) {
        timeToIndex.set(pt.time, idx);
      }

      if (isNav) {
        const area = chart.addSeries(AreaSeries, {
          lineColor: accentColor,
          topColor: isDark ? "rgba(139, 92, 246, 0.28)" : "rgba(124, 58, 237, 0.20)",
          bottomColor: "rgba(124, 58, 237, 0.01)",
          lineWidth: 2,
        });
        area.setData(
          visiblePoints.map((pt) => ({
            time: pt.time,
            value: "nav" in pt ? pt.nav : 0,
          })),
        );
      } else {
        const candlePts = visiblePoints as Array<{
          timestamp: string;
          time: UTCTimestamp;
          open: number;
          high: number;
          low: number;
          close: number;
          volume: number | null;
        }>;

        if (chartStyle === "candles") {
          const candles = chart.addSeries(CandlestickSeries, {
            upColor,
            downColor,
            wickUpColor: upColor,
            wickDownColor: downColor,
            borderUpColor: upColor,
            borderDownColor: downColor,
          });
          candles.setData(
            candlePts.map((c) => ({
              time: c.time,
              open: c.open,
              high: c.high,
              low: c.low,
              close: c.close,
            })),
          );
        } else {
          const line = chart.addSeries(LineSeries, {
            color: accentColor,
            lineWidth: 2,
          });
          line.setData(
            candlePts.map((c) => ({
              time: c.time,
              value: c.close,
            })),
          );
        }

        const hasVolume = candlePts.some((c) => c.volume !== null && c.volume > 0);
        if (hasVolume) {
          const vol = chart.addSeries(HistogramSeries, {
            priceFormat: { type: "volume" },
            priceScaleId: "volume",
          });
          chart.priceScale("volume").applyOptions({
            scaleMargins: { top: 0.8, bottom: 0 },
          });
          vol.setData(
            candlePts.map((c) => ({
              time: c.time,
              value: c.volume ?? 0,
              color: c.close >= c.open
                ? isDark ? "rgba(52, 211, 153, 0.35)" : "rgba(5, 122, 85, 0.28)"
                : isDark ? "rgba(251, 113, 133, 0.35)" : "rgba(190, 18, 60, 0.28)",
            })),
          );
        }
      }

      chart.timeScale().fitContent();

      chart.subscribeCrosshairMove((param) => {
        if (!param.time || typeof param.time !== "number") {
          setHoverIdx(null);
          return;
        }
        const idx = timeToIndex.get(param.time);
        setHoverIdx(idx !== undefined ? idx : null);
      });

      const resizeObs = new ResizeObserver((entries) => {
        const rect = entries[0]?.contentRect;
        if (rect && rect.width > 0 && chart) {
          chart.applyOptions({
            width: Math.floor(rect.width),
            height: window.innerWidth < 600 ? 250 : 330,
          });
        }
      });
      resizeObs.observe(el);

      return () => {
        resizeObs.disconnect();
        chart?.remove();
      };
    } catch {
      return undefined;
    }
  }, [chartStyle, isDark, isNav, visiblePoints]);

  if (visiblePoints.length === 0) {
    return (
      <div className="banner banner-info">
        <strong>{isNav ? "No NAV observations available" : "No OHLC observations available"}</strong>
        <span>
          {isNav
            ? "Mutual fund and commodity fund series render NAV only and never fabricate OHLC candles."
            : "Missing intervals are kept explicit rather than zero-filled."}
        </span>
      </div>
    );
  }

  const activePoint =
    hoverIdx !== null && visiblePoints[hoverIdx]
      ? visiblePoints[hoverIdx]
      : visiblePoints[visiblePoints.length - 1];

  const rangeOptions =
    uniquePoints.length > 10
      ? [
          { label: "All", val: 0 },
          { label: "90D", val: 90 },
          { label: "30D", val: 30 },
          { label: "10D", val: 10 },
        ]
      : [
          { label: "All", val: 0 },
          { label: "3 bars", val: 3 },
          { label: "2 bars", val: 2 },
        ];

  return (
    <div className="stack">
      <div className="row-between" style={{ gap: 10, flexWrap: "wrap" }}>
        {isNav && "nav" in activePoint ? (
          <div className="row small tabular" style={{ gap: 10, flexWrap: "wrap" }}>
            <span style={{ fontWeight: 600 }}>{formatShortDate(activePoint.timestamp)}</span>
            <span>NAV: {formatInr(activePoint.nav)}</span>
            <span className="muted">Published NAV line (never OHLC)</span>
          </div>
        ) : "open" in activePoint ? (
          <div className="row small tabular" style={{ gap: 10, flexWrap: "wrap" }}>
            <span style={{ fontWeight: 600 }}>{formatShortDate(activePoint.timestamp)}</span>
            <span>O {formatInr(activePoint.open)}</span>
            <span>H {formatInr(activePoint.high)}</span>
            <span>L {formatInr(activePoint.low)}</span>
            <span>C {formatInr(activePoint.close)}</span>
            <span className="muted">
              Vol {activePoint.volume != null ? activePoint.volume.toLocaleString("en-IN") : "—"}
            </span>
          </div>
        ) : null}

        <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
          {!isNav && (
            <div className="filter-pills">
              <button
                type="button"
                className={`filter-pill ${chartStyle === "candles" ? "active" : ""}`}
                style={{ padding: "3px 10px", fontSize: 11.5 }}
                onClick={() => setChartStyle("candles")}
              >
                Candles
              </button>
              <button
                type="button"
                className={`filter-pill ${chartStyle === "line" ? "active" : ""}`}
                style={{ padding: "3px 10px", fontSize: 11.5 }}
                onClick={() => setChartStyle("line")}
              >
                Line
              </button>
            </div>
          )}

          <div className="filter-pills">
            {rangeOptions.map((opt) => (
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
      </div>

      <div
        ref={containerRef}
        className="chart-frame"
        style={{ width: "100%", minHeight: 250, padding: 6 }}
        role="img"
        aria-label={`${isNav ? "NAV history" : "Price and volume"} chart for ${series.instrument_id} (${visiblePoints.length} observations)`}
      />

      <div className="row-between small muted" style={{ flexWrap: "wrap", gap: 8 }}>
        <span>
          Currency: INR · {series.synthetic ? "Synthetic fixture history" : "Unadjusted daily observations"}
        </span>
        <a
          href="https://www.tradingview.com/lightweight-charts/"
          target="_blank"
          rel="noopener noreferrer"
          className="small muted"
          style={{ textDecoration: "underline", textUnderlineOffset: 2 }}
        >
          Charting by TradingView Lightweight Charts
        </a>
      </div>

      <details open={showTable} onToggle={(e) => setShowTable((e.currentTarget as HTMLDetailsElement).open)}>
        <summary className="small" style={{ cursor: "pointer", fontWeight: 600, color: "var(--accent)" }}>
          Accessible data table ({visiblePoints.length} {isNav ? "NAV points" : "OHLCV bars"})
        </summary>
        <div className="table-wrap" style={{ marginTop: 10 }}>
          <table>
            <caption className="sr-only">
              {isNav ? `NAV data table for ${series.instrument_id}` : `OHLCV data table for ${series.instrument_id}`}
            </caption>
            <thead>
              {isNav ? (
                <tr>
                  <th>Timestamp (IST)</th>
                  <th className="num">NAV (INR)</th>
                </tr>
              ) : (
                <tr>
                  <th>Timestamp (IST)</th>
                  <th className="num">Open</th>
                  <th className="num">High</th>
                  <th className="num">Low</th>
                  <th className="num">Close</th>
                  <th className="num">Volume</th>
                </tr>
              )}
            </thead>
            <tbody>
              {[...visiblePoints].reverse().map((pt) =>
                isNav && "nav" in pt ? (
                  <tr key={pt.timestamp}>
                    <td>{formatTimestamp(pt.timestamp)}</td>
                    <td className="num tabular">{formatInr(pt.nav)}</td>
                  </tr>
                ) : "open" in pt ? (
                  <tr key={pt.timestamp}>
                    <td>{formatTimestamp(pt.timestamp)}</td>
                    <td className="num tabular">{formatInr(pt.open)}</td>
                    <td className="num tabular">{formatInr(pt.high)}</td>
                    <td className="num tabular">{formatInr(pt.low)}</td>
                    <td className="num tabular">{formatInr(pt.close)}</td>
                    <td className="num tabular">
                      {pt.volume != null ? pt.volume.toLocaleString("en-IN") : "—"}
                    </td>
                  </tr>
                ) : null,
              )}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
