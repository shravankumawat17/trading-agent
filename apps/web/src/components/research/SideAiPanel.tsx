"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { AssetType } from "@/api/client-wrapper/types";
import { Badge } from "@/components/ui/Badge";
import { IconArrowUp, IconSparkles, IconX } from "@/components/ui/Icons";
import { ASSET_TYPE_LABELS, formatInr } from "@/lib/format";
import { useWorkspace } from "@/lib/workspace-context";

const SIDE_AI_SESSION_KEY = "ira-side-ai-session-id";

interface SideAiMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  meta?: string;
  synthetic?: boolean;
}

export interface SideAiPanelProps {
  /** Optional stock/instrument context when analysing or viewing a specific asset */
  instrumentId?: string;
  instrumentName?: string;
  symbol?: string;
  assetType?: AssetType;
  priceInr?: string;
  changeLabel?: string;
  /** Optional synthetic/demo metadata for offline mode */
  demoThesis?: string;
  demoRisks?: string[];
  demoCatalysts?: string[];
  demoInvalidation?: string;
  /** Header title override */
  title?: string;
  /** Optional callback to collapse/hide the panel */
  onClose?: () => void;
  /** Optional extra class name */
  className?: string;
}

function renderInlineFormatting(text: string): React.ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    const key = `sa-in-${idx}-${part.slice(0, 8)}`;
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={key}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={key}
          className="mono"
          style={{ fontSize: "0.88em", padding: "1px 4px", borderRadius: 4, background: "var(--bg-muted)" }}
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return part;
  });
}

function SideAiFormattedText({ text }: { text: string }) {
  const lines = text.split(/\r?\n/);
  return (
    <div className="stack" style={{ gap: 4, lineHeight: 1.5 }}>
      {lines.map((raw, idx) => {
        const line = raw.trim();
        const key = `sa-ln-${idx}-${line.slice(0, 10)}`;
        if (!line) return <div key={key} style={{ height: 3 }} />;
        if (line.startsWith("### ") || line.startsWith("## ") || line.startsWith("# ")) {
          return (
            <strong key={key} style={{ fontSize: 12.5, color: "var(--text-primary)", marginTop: 2 }}>
              {renderInlineFormatting(line.replace(/^#{1,3}\s+/, ""))}
            </strong>
          );
        }
        if (line.startsWith("- ") || line.startsWith("* ")) {
          return (
            <div key={key} style={{ display: "flex", gap: 6, paddingLeft: 2 }}>
              <span style={{ color: "var(--accent)", fontWeight: 700 }}>•</span>
              <span>{renderInlineFormatting(line.slice(2))}</span>
            </div>
          );
        }
        return (
          <p key={key} style={{ margin: 0 }}>
            {renderInlineFormatting(line)}
          </p>
        );
      })}
    </div>
  );
}

function buildDemoReply(prompt: string, props: SideAiPanelProps): string {
  const lower = prompt.toLowerCase();
  const label = props.instrumentName || props.symbol || props.instrumentId || "Indian markets";
  const pricePart = props.priceInr ? ` at ${formatInr(props.priceInr)}` : "";

  if (!props.instrumentId) {
    return [
      `**Synthetic Screener Note** (offline demo mode)`,
      `- Query: "${prompt}"`,
      `- Active fixture candidates include **EQ-A** (₹900, eligible), **EQ-D** (₹1,200, eligible), **ETF-A** (₹110), **MF-A** (NAV ₹250), and **GOLD-A** (₹75).`,
      `- Connect the local backend with Upstox + Ollama for live NSE/BSE screening and real quotes.`,
    ].join("\n");
  }

  if (lower.includes("risk") || lower.includes("invalidat") || lower.includes("downside")) {
    const risks = props.demoRisks?.length
      ? props.demoRisks.map((r) => `- ${r}`).join("\n")
      : "- Quote freshness, liquidity spread, and horizon-specific volatility.";
    return [
      `**Key Risks for ${label}**${pricePart}`,
      risks,
      props.demoInvalidation ? `\n**Invalidation:** ${props.demoInvalidation}` : "",
    ]
      .filter(Boolean)
      .join("\n");
  }

  if (lower.includes("catalyst") || lower.includes("upside") || lower.includes("thesis") || lower.includes("why")) {
    const cats = props.demoCatalysts?.length
      ? props.demoCatalysts.map((c) => `- ${c}`).join("\n")
      : "- Verify upcoming filings, volume trend, and sector peer relative strength.";
    return [
      `**Thesis & Catalysts — ${label}**${pricePart}`,
      props.demoThesis ? props.demoThesis : `Evaluating ${label} within the configured INR budget and horizon.`,
      `\n**Catalysts:**`,
      cats,
    ].join("\n");
  }

  return [
    `**${label}** (${props.instrumentId})${pricePart}${props.changeLabel && props.changeLabel !== "—" ? ` · ${props.changeLabel}` : ""}`,
    props.demoThesis ? props.demoThesis : `Viewing synthetic fixture series for ${label}.`,
    props.demoRisks?.length ? `- Top risk: ${props.demoRisks[0]}` : "",
    props.demoCatalysts?.length ? `- Key catalyst: ${props.demoCatalysts[0]}` : "",
    `\n_Offline demo reply — start the local backend for live AI chat._`,
  ]
    .filter(Boolean)
    .join("\n");
}

export function SideAiPanel(props: SideAiPanelProps) {
  const {
    instrumentId,
    instrumentName,
    symbol,
    assetType,
    priceInr,
    changeLabel,
    title = "Side AI",
    onClose,
    className = "",
  } = props;

  const { mode } = useWorkspace();
  const [messages, setMessages] = useState<SideAiMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const stockLabel = symbol || instrumentName || instrumentId || "this stock";

  const quickPrompts = useMemo(() => {
    if (instrumentId) {
      return [
        `Summarize current price & trend for ${stockLabel}`,
        `What are the key risks & invalidation levels for ${stockLabel}?`,
        `How does ${stockLabel} compare with same-category peers?`,
        `Is ${stockLabel} suitable for a 1-month moderate-risk horizon?`,
      ];
    }
    return [
      "Blue chip NSE stocks under ₹1,500",
      "Top liquid Nifty & Gold ETFs right now",
      "Compare large-cap IT vs banking momentum",
      "Low-volatility stocks for a 30-day horizon",
    ];
  }, [instrumentId, stockLabel]);

  // Clear error banner when switching instruments
  useEffect(() => {
    if (instrumentId !== undefined) {
      setErrorMsg(null);
    }
  }, [instrumentId]);

  useEffect(() => {
    if (scrollRef.current && (messages.length > 0 || pending)) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, pending]);

  const ensureSessionId = useCallback(async (forceNew = false): Promise<string> => {
    if (!forceNew && typeof window !== "undefined") {
      const existing = window.localStorage.getItem(SIDE_AI_SESSION_KEY);
      if (existing) return existing;
    }
    const res = await fetch("/api/v1/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: instrumentId ? `Stock AI · ${stockLabel}` : "Side AI Screener",
      }),
    });
    if (!res.ok) {
      throw new Error(`Unable to start AI session (HTTP ${res.status})`);
    }
    const created = (await res.json()) as { id: string };
    if (typeof window !== "undefined") {
      window.localStorage.setItem(SIDE_AI_SESSION_KEY, created.id);
    }
    return created.id;
  }, [instrumentId, stockLabel]);

  const sendMessage = useCallback(
    async (rawText: string) => {
      const text = rawText.trim();
      if (!text || pending) return;

      setErrorMsg(null);
      setDraft("");
      const userMsg: SideAiMessage = {
        id: `u-${Date.now()}`,
        role: "user",
        text,
      };
      setMessages((prev) => [...prev, userMsg]);
      setPending(true);

      if (mode === "demo") {
        window.setTimeout(() => {
          const reply = buildDemoReply(text, props);
          setMessages((prev) => [
            ...prev,
            {
              id: `a-${Date.now()}`,
              role: "assistant",
              text: reply,
              meta: "Synthetic demo",
              synthetic: true,
            },
          ]);
          setPending(false);
        }, 180);
        return;
      }

      const contextPrefix = instrumentId
        ? `[Context: User is currently viewing ${instrumentName ?? stockLabel} (${instrumentId})${
            assetType ? `, ${ASSET_TYPE_LABELS[assetType]}` : ""
          }${priceInr ? `, latest price INR ${priceInr}` : ""}${
            changeLabel && changeLabel !== "—" ? `, day change ${changeLabel}` : ""
          }.] `
        : "";
      const payloadText = `${contextPrefix}${text}`;

      try {
        let sessionId = await ensureSessionId(false);
        let res = await fetch(`/api/v1/sessions/${encodeURIComponent(sessionId)}/chat`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: payloadText, parent_run_id: null }),
        });

        // If stored session no longer exists in DB (e.g. DB reset), create a fresh one and retry once
        if (res.status === 404) {
          sessionId = await ensureSessionId(true);
          res = await fetch(`/api/v1/sessions/${encodeURIComponent(sessionId)}/chat`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ text: payloadText, parent_run_id: null }),
          });
        }

        if (!res.ok) {
          let detail = `HTTP ${res.status}`;
          try {
            const errJson = (await res.json()) as { message?: string; detail?: string };
            detail = errJson.message || errJson.detail || detail;
          } catch {
            // ignore
          }
          throw new Error(detail);
        }

        const data = (await res.json()) as {
          text: string;
          provider?: string;
          model?: string;
          synthetic?: boolean;
          lookups?: Array<{ symbol?: string; price_inr?: string | number }>;
        };

        const lookupSummary =
          data.lookups && data.lookups.length > 0
            ? data.lookups
                .slice(0, 2)
                .map((l) => `${l.symbol ?? "Stock"} ₹${l.price_inr ?? "—"}`)
                .join(" · ")
            : "";
        const modelLabel = data.model ?? data.provider ?? "AI";
        const meta = lookupSummary ? `${lookupSummary} · ${modelLabel}` : modelLabel;

        setMessages((prev) => [
          ...prev,
          {
            id: `a-${Date.now()}`,
            role: "assistant",
            text: data.text,
            meta,
            synthetic: Boolean(data.synthetic),
          },
        ]);
      } catch (err) {
        const msg = err instanceof Error ? err.message : "Failed to reach AI backend.";
        setErrorMsg(msg);
      } finally {
        setPending(false);
      }
    },
    [assetType, changeLabel, ensureSessionId, instrumentId, instrumentName, mode, pending, priceInr, props, stockLabel],
  );

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage(draft);
    }
  };

  const inputBox = (
    <div className="side-ai-input-wrap">
      <textarea
        className="side-ai-textarea"
        rows={messages.length === 0 ? 3 : 2}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder={
          instrumentId
            ? `Ask about ${stockLabel}, price action, risks…`
            : "Blue chip stocks losing this year…"
        }
        aria-label={instrumentId ? `Ask Side AI about ${stockLabel}` : "Ask Side AI"}
        disabled={pending}
      />
      <div className="side-ai-input-footer">
        <span className="small muted" style={{ fontSize: 10.5 }}>
          Enter to send
        </span>
        <button
          type="button"
          className="side-ai-send-btn"
          onClick={() => sendMessage(draft)}
          disabled={!draft.trim() || pending}
          aria-label="Send message to Side AI"
          title="Send"
        >
          <IconArrowUp size={13} />
        </button>
      </div>
    </div>
  );

  return (
    <aside className={`side-ai-panel ${className}`.trim()} aria-label="In-built Side AI">
      <div className="side-ai-head">
        <div className="row" style={{ gap: 6 }}>
          <span className="side-ai-sparkle" aria-hidden="true">
            <IconSparkles size={14} />
          </span>
          <span className="side-ai-title">{title}</span>
          <Badge
            label={mode === "demo" ? "DEMO" : "IN-BUILT"}
            tone={mode === "demo" ? "warning" : "info"}
          />
        </div>
        <div className="row" style={{ gap: 4 }}>
          {messages.length > 0 && (
            <button
              type="button"
              className="side-ai-icon-btn"
              onClick={() => {
                setMessages([]);
                setErrorMsg(null);
              }}
              title="Clear chat"
            >
              Clear
            </button>
          )}
          {onClose && (
            <button
              type="button"
              className="side-ai-icon-btn"
              onClick={onClose}
              aria-label="Collapse Side AI"
              title="Hide Side AI"
            >
              <IconX size={13} />
            </button>
          )}
        </div>
      </div>

      {instrumentId && (
        <div className="side-ai-context-chip">
          <div className="row" style={{ gap: 6, minWidth: 0 }}>
            <strong style={{ fontSize: 12, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
              {stockLabel}
            </strong>
            {symbol && symbol !== stockLabel && (
              <span className="small muted mono" style={{ fontSize: 10.5 }}>
                {symbol}
              </span>
            )}
          </div>
          {priceInr && (
            <span className="tabular" style={{ fontSize: 12, fontWeight: 600, whiteSpace: "nowrap" }}>
              {formatInr(priceInr)}
            </span>
          )}
        </div>
      )}

      {messages.length === 0 ? (
        <div className="side-ai-empty-body">
          {inputBox}

          <div className="side-ai-prompts-section">
            <div className="side-ai-prompts-label">
              {instrumentId ? "QUICK ANALYSIS" : "QUICK REQUESTS"}
            </div>
            <div className="side-ai-prompts-list">
              {quickPrompts.map((q) => (
                <button
                  key={q}
                  type="button"
                  className="side-ai-prompt-item"
                  onClick={() => sendMessage(q)}
                  disabled={pending}
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <>
          <div ref={scrollRef} className="side-ai-messages" aria-live="polite">
            {messages.map((m) => (
              <div
                key={m.id}
                className={`side-ai-msg ${m.role === "user" ? "is-user" : "is-assistant"}`}
              >
                {m.role === "user" ? (
                  <span>{m.text}</span>
                ) : (
                  <div className="stack" style={{ gap: 4 }}>
                    <SideAiFormattedText text={m.text} />
                    {m.meta && (
                      <span className="side-ai-msg-meta">
                        {m.meta}
                      </span>
                    )}
                  </div>
                )}
              </div>
            ))}
            {pending && (
              <div className="side-ai-msg is-assistant">
                <span className="small muted">Thinking…</span>
              </div>
            )}
            {errorMsg && (
              <div className="side-ai-error" role="alert">
                {errorMsg}
              </div>
            )}
          </div>
          <div className="side-ai-bottom-dock">{inputBox}</div>
        </>
      )}
    </aside>
  );
}
