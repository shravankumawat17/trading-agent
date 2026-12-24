"use client";

import type { ReactNode } from "react";
import { useEffect, useRef, useState } from "react";

/**
 * Editorial masked word-by-word reveal triggered on mount or viewport entry.
 */
export function SplitTextReveal({
  text,
  as = "span",
  className = "",
  staggerMs = 42,
  immediate = false,
}: {
  text: string;
  as?: "h1" | "h2" | "h3" | "p" | "span";
  className?: string;
  staggerMs?: number;
  immediate?: boolean;
}) {
  const ref = useRef<HTMLElement>(null);
  const [visible, setVisible] = useState(immediate);

  useEffect(() => {
    if (immediate) {
      setVisible(true);
      return;
    }
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") {
      setVisible(true);
      return;
    }
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setVisible(true);
          obs.disconnect();
        }
      },
      { threshold: 0.18 },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [immediate]);

  const words = text.split(" ");
  let cursor = 0;
  const wordTokens = words.map((word) => {
    const token = { word, key: `${cursor}-${word}` };
    cursor += word.length + 1;
    return token;
  });
  const Tag = as;

  return (
    <Tag
      ref={ref as React.RefObject<never>}
      className={`split-reveal ${visible ? "is-visible" : ""} ${className}`.trim()}
    >
      {wordTokens.map((item, idx) => (
        <span key={item.key} className="split-word-mask">
          <span
            className="split-word-inner"
            style={{ transitionDelay: `${idx * staggerMs}ms` }}
          >
            {item.word}
            {idx < wordTokens.length - 1 ? "\u00A0" : ""}
          </span>
        </span>
      ))}
    </Tag>
  );
}

/**
 * Smooth rolling counter when entering the viewport.
 */
export function RollingNumber({
  value,
  suffix = "",
  prefix = "",
  durationMs = 950,
}: {
  value: number;
  suffix?: string;
  prefix?: string;
  durationMs?: number;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const [display, setDisplay] = useState(value);
  const animatedRef = useRef(false);

  useEffect(() => {
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    if (reduced || animatedRef.current) {
      setDisplay(value);
      return;
    }

    const startAnim = () => {
      if (animatedRef.current) return;
      animatedRef.current = true;
      const start = performance.now();
      const tick = (now: number) => {
        const t = Math.min(1, (now - start) / durationMs);
        const eased = 1 - (1 - t) ** 3;
        setDisplay(Math.round(value * eased));
        if (t < 1) {
          window.requestAnimationFrame(tick);
        }
      };
      window.requestAnimationFrame(tick);
    };

    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") {
      startAnim();
      return;
    }

    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          startAnim();
          obs.disconnect();
        }
      },
      { threshold: 0.25 },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [durationMs, value]);

  return (
    <span ref={ref} className="tabular">
      {prefix}
      {display.toLocaleString("en-IN")}
      {suffix}
    </span>
  );
}

/**
 * 2D cursor-tracked violet spotlight card surface.
 */
export function SpotlightCard({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  const cardRef = useRef<HTMLDivElement>(null);

  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const el = cardRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    el.style.setProperty("--mx", `${x}px`);
    el.style.setProperty("--my", `${y}px`);
  };

  return (
    <div
      ref={cardRef}
      onPointerMove={onPointerMove}
      className={`spotlight-card ${className}`.trim()}
    >
      {children}
    </div>
  );
}

/**
 * Interactive SVG Flip Card: hover or click to flip between front insight and back verification proof.
 */
export function SvgFlipCard({
  step,
  title,
  summary,
  proofTitle,
  proofDetail,
  svgKind,
}: {
  step: string;
  title: string;
  summary: string;
  proofTitle: string;
  proofDetail: string;
  svgKind: "radar" | "pulse" | "layers" | "shield";
}) {
  const [flipped, setFlipped] = useState(false);

  return (
    <button
      type="button"
      className={`svg-flip-card ${flipped ? "is-flipped" : ""}`}
      onClick={() => setFlipped((v) => !v)}
      aria-pressed={flipped}
      aria-label={`${title} — click to flip card`}
    >
      <span className="svg-flip-inner">
        <span className="svg-flip-face svg-flip-front">
          <span className="svg-flip-top">
            <span className="svg-flip-step mono">STEP {step}</span>
            <span className="svg-flip-icon" aria-hidden="true">
              <FlipVectorIcon kind={svgKind} />
            </span>
          </span>
          <span className="svg-flip-title">{title}</span>
          <span className="svg-flip-summary">{summary}</span>
          <span className="svg-flip-hint">Hover or click to inspect guarantee ↻</span>
        </span>

        <span className="svg-flip-face svg-flip-back">
          <span className="svg-flip-top">
            <span className="svg-flip-step mono" style={{ color: "#c4b5fd" }}>
              VERIFIED · {step}
            </span>
            <span className="svg-flip-icon svg-flip-icon-back" aria-hidden="true">
              <FlipVectorIcon kind={svgKind} />
            </span>
          </span>
          <span className="svg-flip-title" style={{ color: "#ffffff" }}>
            {proofTitle}
          </span>
          <span className="svg-flip-summary" style={{ color: "rgba(244, 244, 248, 0.84)" }}>
            {proofDetail}
          </span>
          <span className="svg-flip-hint" style={{ color: "#c4b5fd" }}>
            Click to flip back ↺
          </span>
        </span>
      </span>
    </button>
  );
}

function FlipVectorIcon({ kind }: { kind: "radar" | "pulse" | "layers" | "shield" }) {
  if (kind === "radar") {
    return (
      <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true">
        <circle cx="12" cy="12" r="9" className="svg-draw-path" />
        <circle cx="12" cy="12" r="4.5" strokeOpacity="0.6" />
        <path d="M12 12l5.5-5.5" strokeLinecap="round" />
      </svg>
    );
  }
  if (kind === "pulse") {
    return (
      <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true">
        <path d="M3 12h4l2.5-6 4 12 2.5-6H21" strokeLinecap="round" strokeLinejoin="round" className="svg-draw-path" />
      </svg>
    );
  }
  if (kind === "layers") {
    return (
      <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true">
        <path d="M12 3l9 4.5-9 4.5-9-4.5L12 3z" strokeLinejoin="round" className="svg-draw-path" />
        <path d="M3 12l9 4.5 9-4.5" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M3 16.5L12 21l9-4.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    );
  }
  return (
    <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true">
      <path d="M12 3l7 3v5c0 4.5-3 8.2-7 9.8-4-1.6-7-5.3-7-9.8V6l7-3z" strokeLinejoin="round" className="svg-draw-path" />
      <path d="M9.5 12.2l1.8 1.8 3.5-3.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

const TICKER_ITEMS = [
  { symbol: "RELIANCE", exchange: "NSE", tag: "Energy & Digital" },
  { symbol: "TCS", exchange: "NSE", tag: "IT Services" },
  { symbol: "HDFCBANK", exchange: "NSE", tag: "Private Banking" },
  { symbol: "INFY", exchange: "NSE", tag: "Enterprise AI & IT" },
  { symbol: "ICICIBANK", exchange: "NSE", tag: "Financials" },
  { symbol: "SBIN", exchange: "NSE", tag: "PSU Banking" },
  { symbol: "BHARTIARTL", exchange: "NSE", tag: "Telecom" },
  { symbol: "LT", exchange: "NSE", tag: "Infrastructure" },
  { symbol: "ITC", exchange: "NSE", tag: "Consumer Staples" },
  { symbol: "NIFTYBEES", exchange: "NSE ETF", tag: "Index ETF" },
];

/**
 * Smooth 2D kinetic marquee highlighting Indian NSE leaders.
 */
export function MarketTickerMarquee() {
  const doubled = [
    ...TICKER_ITEMS.map((item) => ({ ...item, copy: "a" })),
    ...TICKER_ITEMS.map((item) => ({ ...item, copy: "b" })),
  ];
  return (
    <section className="ticker-marquee-shell" aria-label="Featured NSE leaders">
      <div className="ticker-marquee-track">
        {doubled.map((item) => (
          <div key={`${item.copy}-${item.symbol}`} className="ticker-pill">
            <span className="ticker-dot" aria-hidden="true" />
            <strong>{item.symbol}</strong>
            <span className="ticker-ex">{item.exchange}</span>
            <span className="ticker-tag">{item.tag}</span>
          </div>
        ))}
      </div>
    </section>
  );
}
