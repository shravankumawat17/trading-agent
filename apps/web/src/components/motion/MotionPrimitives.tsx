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
      aria-label={`${title} — ${flipped ? "showing stage details" : "select to view stage details"}`}
    >
      <span className="svg-flip-inner">
        <span className="svg-flip-face svg-flip-front" aria-hidden={flipped}>
          <span className="svg-flip-top">
            <span className="svg-flip-step mono">STEP {step}</span>
            <span className="svg-flip-icon" aria-hidden="true">
              <FlipVectorIcon kind={svgKind} />
            </span>
          </span>
          <span className="svg-flip-title">{title}</span>
          <span className="svg-flip-summary">{summary}</span>
          <span className="svg-flip-hint">Click or press Enter for stage details ↻</span>
        </span>

        <span className="svg-flip-face svg-flip-back" aria-hidden={!flipped}>
          <span className="svg-flip-top">
            <span className="svg-flip-step mono" style={{ color: "#c4b5fd" }}>
              STAGE · {step}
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
            Click to return ↺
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

/**
 * React Spring-style imperative 2D spring solver for tactile tilt & magnetic pull.
 */
export function TiltSpringCard({
  children,
  className = "",
  maxTilt = 6,
}: {
  children: ReactNode;
  className?: string;
  maxTilt?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const springRef = useRef({
    rx: 0,
    ry: 0,
    vx: 0,
    vy: 0,
    tx: 0,
    ty: 0,
    raf: 0,
  });

  const stepSpring = () => {
    const s = springRef.current;
    const el = ref.current;
    if (!el) return;
    const tension = 0.14;
    const friction = 0.78;
    s.vx = (s.vx + (s.tx - s.rx) * tension) * friction;
    s.vy = (s.vy + (s.ty - s.ry) * tension) * friction;
    s.rx += s.vx;
    s.ry += s.vy;
    el.style.transform = `perspective(900px) rotateX(${s.rx.toFixed(2)}deg) rotateY(${s.ry.toFixed(2)}deg)`;
    if (
      Math.abs(s.tx - s.rx) > 0.02 ||
      Math.abs(s.ty - s.ry) > 0.02 ||
      Math.abs(s.vx) > 0.02 ||
      Math.abs(s.vy) > 0.02
    ) {
      s.raf = window.requestAnimationFrame(stepSpring);
    } else {
      s.raf = 0;
    }
  };

  const kick = () => {
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    if (reduced) return;
    if (!springRef.current.raf) {
      springRef.current.raf = window.requestAnimationFrame(stepSpring);
    }
  };

  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const el = ref.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const px = (e.clientX - rect.left) / rect.width;
    const py = (e.clientY - rect.top) / rect.height;
    el.style.setProperty("--mx", `${e.clientX - rect.left}px`);
    el.style.setProperty("--my", `${e.clientY - rect.top}px`);
    springRef.current.tx = (0.5 - py) * maxTilt * 2;
    springRef.current.ty = (px - 0.5) * maxTilt * 2;
    kick();
  };

  const onPointerLeave = () => {
    springRef.current.tx = 0;
    springRef.current.ty = 0;
    kick();
  };

  return (
    <div
      ref={ref}
      onPointerMove={onPointerMove}
      onPointerLeave={onPointerLeave}
      className={`spotlight-card tilt-spring-card ${className}`.trim()}
    >
      {children}
    </div>
  );
}

/**
 * ReactBits-inspired Blur-to-Sharp word reveal.
 */
export function BlurTextReveal({
  text,
  as = "p",
  className = "",
  staggerMs = 28,
}: {
  text: string;
  as?: "h1" | "h2" | "p" | "span";
  className?: string;
  staggerMs?: number;
}) {
  const ref = useRef<HTMLElement>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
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
      { threshold: 0.15 },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  const words = text.split(" ");
  let cursor = 0;
  const tokens = words.map((w) => {
    const item = { w, key: `${cursor}-${w}` };
    cursor += w.length + 1;
    return item;
  });
  const Tag = as;

  return (
    <Tag
      ref={ref as React.RefObject<never>}
      className={`blur-reveal ${visible ? "is-visible" : ""} ${className}`.trim()}
    >
      {tokens.map((t, idx) => (
        <span
          key={t.key}
          className="blur-word"
          style={{ transitionDelay: `${idx * staggerMs}ms` }}
        >
          {t.w}
          {idx < tokens.length - 1 ? "\u00A0" : ""}
        </span>
      ))}
    </Tag>
  );
}

/**
 * ReactBits-inspired metallic shimmer badge.
 */
export function ShinyBadge({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return <span className={`shiny-badge ${className}`.trim()}>{children}</span>;
}

/**
 * ReactBits-inspired 2D ClickSpark layer — radiates clean violet sparks on clicks.
 */
export function ClickSparkLayer({ children }: { children: ReactNode }) {
  const hostRef = useRef<HTMLDivElement>(null);

  const spawnSparks = (e: React.PointerEvent<HTMLDivElement>) => {
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    if (reduced || !hostRef.current) return;
    const host = hostRef.current;
    const rect = host.getBoundingClientRect();
    const cx = e.clientX - rect.left;
    const cy = e.clientY - rect.top;

    const ring = document.createElement("span");
    ring.className = "click-spark-ring";
    ring.style.left = `${cx}px`;
    ring.style.top = `${cy}px`;
    host.appendChild(ring);

    const rays = 8;
    for (let i = 0; i < rays; i += 1) {
      const spark = document.createElement("span");
      spark.className = "click-spark-ray";
      const angle = (Math.PI * 2 * i) / rays;
      spark.style.left = `${cx}px`;
      spark.style.top = `${cy}px`;
      spark.style.setProperty("--dx", `${Math.cos(angle) * 26}px`);
      spark.style.setProperty("--dy", `${Math.sin(angle) * 26}px`);
      spark.style.setProperty("--rot", `${(angle * 180) / Math.PI}deg`);
      host.appendChild(spark);
      window.setTimeout(() => spark.remove(), 460);
    }
    window.setTimeout(() => ring.remove(), 460);
  };

  return (
    <div ref={hostRef} onPointerDown={spawnSparks} className="click-spark-host">
      {children}
    </div>
  );
}

/**
 * Anime.js-inspired staggered SVG path drawing + kinetic pulse nodes.
 */
export function AnimeSvgChartDraw() {
  const ref = useRef<SVGSVGElement>(null);
  const [drawn, setDrawn] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") {
      setDrawn(true);
      return;
    }
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setDrawn(true);
          obs.disconnect();
        }
      },
      { threshold: 0.2 },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  return (
    <svg
      ref={ref}
      viewBox="0 0 360 110"
      className={`anime-svg-stage ${drawn ? "is-drawn" : ""}`}
      fill="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="rl-anime-grad" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#5b21b6" />
          <stop offset="55%" stopColor="#7c3aed" />
          <stop offset="100%" stopColor="#10b981" />
        </linearGradient>
      </defs>
      <path d="M12 88 H348" stroke="#e2dff0" strokeWidth="1" strokeDasharray="4 4" />
      <path d="M12 56 H348" stroke="#e2dff0" strokeWidth="1" strokeDasharray="4 4" />
      <path d="M12 24 H348" stroke="#e2dff0" strokeWidth="1" strokeDasharray="4 4" />
      <path
        d="M16 84 C54 80, 68 62, 102 66 C136 70, 152 44, 186 48 C220 52, 242 28, 276 32 C304 35, 326 18, 344 14"
        stroke="url(#rl-anime-grad)"
        strokeWidth="2.8"
        strokeLinecap="round"
        className="anime-path-line"
      />
      <circle cx="102" cy="66" r="4" fill="#6d28d9" className="anime-node anime-node-1" />
      <circle cx="186" cy="48" r="4" fill="#7c3aed" className="anime-node anime-node-2" />
      <circle cx="276" cy="32" r="4" fill="#7c3aed" className="anime-node anime-node-3" />
      <circle cx="344" cy="14" r="5" fill="#059669" className="anime-node anime-node-4" />
    </svg>
  );
}

/**
 * AutoAnimate-style layout wrapper that smoothly animates child items entering/filtering.
 */
export function AutoAnimateList({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return <div className={`auto-animate-list ${className}`.trim()}>{children}</div>;
}
