"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { createIdempotencyKey, parseApiError } from "@/api/client-wrapper/errors";
import type { AssetType, ResearchRequest } from "@/api/client-wrapper/types";
import { OutvisIcon } from "@/components/brand/OutvisLogo";
import { AiLeftSidebar } from "@/components/research/AiLeftSidebar";
import {
  IconArrowUp,
  IconBrain,
  IconCpu,
  IconFileText,
  IconPanelLeft,
  IconPaperclip,
  IconSliders,
  IconX,
} from "@/components/ui/Icons";
import { demoAdapter } from "@/lib/demo-adapter";
import { ASSET_TYPE_LABELS, STAGE_ORDER } from "@/lib/format";
import {
  type AttachedLocalDoc,
  buildPromptWithDocs,
  formatFileSize,
  parseLocalDocument,
} from "@/lib/local-doc-parser";
import { useWorkspace } from "@/lib/workspace-context";

const ALL_ASSET_TYPES: AssetType[] = [
  "equity",
  "etf",
  "open_end_fund",
  "commodity_etf",
  "commodity_fund",
];

const STARTER_PROMPTS = [
  {
    title: "Analyze a stock",
    prompt: "What is the current Reliance Industries price trend, key risks, and valuation outlook?",
    mode: "ask" as const,
  },
  {
    title: "Find options for ₹5,000",
    prompt: "Find the best NSE cash equities for ₹5,000 over 30 days with moderate risk.",
    mode: "scan" as const,
  },
  {
    title: "ETF vs Gold comparison",
    prompt: "Compare Nifty 50 ETF vs Gold ETF for a 90-day portfolio hedge.",
    mode: "ask" as const,
  },
  {
    title: "Analyze a financial PDF",
    prompt: "Summarize key financial metrics, risks, and catalysts from the attached report.",
    mode: "ask" as const,
  },
];

export default function ResearchStudioPage() {
  const router = useRouter();
  const { mode, health, refreshSessions } = useWorkspace();

  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [brainOpen, setBrainOpen] = useState(false);
  const [showBrain, setShowBrain] = useState(true);
  const [researchMode, setResearchMode] = useState<"ask" | "scan">("ask");

  const [prompt, setPrompt] = useState("");
  const [attachedDocs, setAttachedDocs] = useState<AttachedLocalDoc[]>([]);
  const [docLoading, setDocLoading] = useState(false);

  // Deep Scan parameters
  const [capital, setCapital] = useState("5000.00");
  const [horizonValue, setHorizonValue] = useState("30");
  const [horizonUnit, setHorizonUnit] = useState<ResearchRequest["horizon"]["unit"]>("calendar_day");
  const [assetTypes, setAssetTypes] = useState<AssetType[]>(["equity"]);
  const [risk, setRisk] = useState<NonNullable<ResearchRequest["risk"]>>("moderate");
  const [instrumentIds, setInstrumentIds] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const savedBrain = window.localStorage.getItem("ira-show-brain");
    if (savedBrain === "0") setShowBrain(false);
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const p = params.get("prompt");
    const urlMode = params.get("mode");
    const iid = params.get("instrumentId");
    if (p) setPrompt(p);
    if (iid) setInstrumentIds(iid);
    if (urlMode === "scan") setResearchMode("scan");
    else if (urlMode === "ask") setResearchMode("ask");
  }, []);

  const handleToggleBrain = (next: boolean) => {
    setShowBrain(next);
    setBrainOpen(next);
    try {
      window.localStorage.setItem("ira-show-brain", next ? "1" : "0");
    } catch {
      // ignore
    }
  };

  const handleFilePick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    setDocLoading(true);
    setError(null);
    try {
      const parsed: AttachedLocalDoc[] = [];
      for (const file of Array.from(files)) {
        parsed.push(await parseLocalDocument(file));
      }
      setAttachedDocs((prev) => [...prev, ...parsed]);
    } catch {
      setError("Could not read one of the selected files. Try a PDF, CSV, TXT, or Markdown file.");
    } finally {
      setDocLoading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const removeDoc = (id: string) => {
    setAttachedDocs((prev) => prev.filter((d) => d.id !== id));
  };

  const toggleAssetType = (type: AssetType) => {
    setAssetTypes((prev) =>
      prev.includes(type) ? prev.filter((t) => t !== type) : [...prev, type],
    );
  };

  const submitResearch = async (overridePrompt?: string, overrideMode?: "ask" | "scan") => {
    const activeMode = overrideMode ?? researchMode;
    const rawPrompt = (overridePrompt ?? prompt).trim();
    const finalPrompt = buildPromptWithDocs(rawPrompt, attachedDocs);
    setError(null);

    if (activeMode === "ask") {
      if (!rawPrompt && attachedDocs.length === 0) {
        setError("Ask a question or attach a PDF/document to begin.");
        return;
      }
      const queryText = finalPrompt || `Analyze attached document(s): ${attachedDocs.map((d) => d.name).join(", ")}`;
      setSubmitting(true);
      try {
        if (mode === "demo") {
          const session = demoAdapter.createSession((rawPrompt || attachedDocs[0]?.name || "AI Research").slice(0, 60));
          demoAdapter.postMessage(session.id, queryText);
          await refreshSessions();
          router.push(`/sessions/${encodeURIComponent(session.id)}`);
          return;
        }
        const client = createApiClient();
        const sRes = await client.POST("/api/v1/sessions", {
          params: { header: { "Idempotency-Key": createIdempotencyKey("session") } },
          body: { title: (rawPrompt || attachedDocs[0]?.name || "AI Research").slice(0, 64) },
        });
        if (!sRes.data) {
          const parsed = parseApiError(sRes.error, sRes.response.status);
          setError(`${parsed.code}: ${parsed.message}`);
          return;
        }
        await refreshSessions();
        router.push(
          `/sessions/${encodeURIComponent(sRes.data.id)}?autochat=${encodeURIComponent(queryText)}`,
        );
      } catch (err) {
        const parsed = parseApiError(err, 0);
        setError(`${parsed.code}: ${parsed.message}`);
      } finally {
        setSubmitting(false);
      }
      return;
    }

    // Deep Multi-Stock Scan
    const trimmedCap = capital.trim();
    if (!/^\d+(\.\d{1,2})?$/.test(trimmedCap) || Number(trimmedCap) <= 0) {
      setError("Enter a valid positive INR capital amount.");
      return;
    }
    const hv = Number(horizonValue);
    if (!Number.isInteger(hv) || hv <= 0) {
      setError("Horizon must be a positive whole number.");
      return;
    }
    if (assetTypes.length === 0) {
      setError("Select at least one asset category.");
      return;
    }

    const requestBody: ResearchRequest = {
      allow_cash: true,
      capital_inr: trimmedCap,
      horizon: { value: hv, unit: horizonUnit },
      asset_types: assetTypes,
      objective: "risk_adjusted_opportunity",
      risk,
      sectors: [],
      excluded_instruments: [],
      instrument_ids: instrumentIds.split(",").map((s) => s.trim()).filter(Boolean),
      maximum_positions: 3,
      instructions: finalPrompt,
      parent_run_id: null,
      as_of: mode === "demo" ? "2026-12-21T10:00:00Z" : new Date().toISOString(),
    };

    setSubmitting(true);
    try {
      const scanTitle = rawPrompt
        ? rawPrompt.slice(0, 60)
        : `INR ${trimmedCap} · ${hv} ${horizonUnit.replace("_", " ")} Scan`;
      if (mode === "demo") {
        const session = demoAdapter.createSession(scanTitle);
        const run = demoAdapter.createRun(session.id, requestBody);
        await refreshSessions();
        router.push(`/sessions/${encodeURIComponent(session.id)}/runs/${encodeURIComponent(run.id)}`);
        return;
      }

      const client = createApiClient();
      const sRes = await client.POST("/api/v1/sessions", {
        params: { header: { "Idempotency-Key": createIdempotencyKey("session") } },
        body: { title: scanTitle },
      });
      if (!sRes.data) {
        const parsed = parseApiError(sRes.error, sRes.response.status);
        setError(`${parsed.code}: ${parsed.message}`);
        return;
      }
      const rRes = await client.POST("/api/v1/sessions/{session_id}/runs", {
        params: {
          path: { session_id: sRes.data.id },
          header: { "Idempotency-Key": createIdempotencyKey("run") },
        },
        body: requestBody,
      });
      if (!rRes.data) {
        const parsed = parseApiError(rRes.error, rRes.response.status);
        setError(`${parsed.code}: ${parsed.message}`);
        return;
      }
      await refreshSessions();
      router.push(
        `/sessions/${encodeURIComponent(sRes.data.id)}/runs/${encodeURIComponent(rRes.data.id)}`,
      );
    } catch (err) {
      const parsed = parseApiError(err, 0);
      setError(`${parsed.code}: ${parsed.message}`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submitResearch();
    }
  };

  const modelLabel =
    mode === "demo"
      ? "Outvis Demo Engine"
      : health?.model_provider
        ? `Local · ${health.model_provider}`
        : "Outvis AI";

  return (
    <div className="ai-env-shell">
      <AiLeftSidebar
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        showBrain={showBrain}
        onToggleBrain={handleToggleBrain}
      />

      {/* Center Full-Page Chat Canvas */}
      <div className="ai-env-main">
        <div className="ai-env-topbar">
          <div className="row" style={{ gap: 10 }}>
            <button
              type="button"
              className="btn btn-sm btn-ghost"
              onClick={() => setSidebarOpen((v) => !v)}
              aria-label="Toggle research history sidebar"
              title="Toggle history & controls"
            >
              <IconPanelLeft size={15} />
            </button>
            <div className="row" style={{ gap: 8 }}>
              <OutvisIcon size={20} style={{ color: "var(--accent)" }} />
              <span className="ai-env-model-pill">{modelLabel}</span>
            </div>
          </div>

          <div className="row" style={{ gap: 8 }}>
            <div className="ai-env-mode-switch" role="tablist" aria-label="Research mode">
              <button
                type="button"
                role="tab"
                aria-selected={researchMode === "ask"}
                className={`ai-env-mode-btn ${researchMode === "ask" ? "active" : ""}`}
                onClick={() => setResearchMode("ask")}
              >
                Quick Ask
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={researchMode === "scan"}
                className={`ai-env-mode-btn ${researchMode === "scan" ? "active" : ""}`}
                onClick={() => setResearchMode("scan")}
              >
                <IconSliders size={12} />
                <span>Deep Scan</span>
              </button>
            </div>

            <button
              type="button"
              className={`ai-env-brain-btn ${brainOpen ? "active" : ""}`}
              onClick={() => setBrainOpen((v) => !v)}
              aria-expanded={brainOpen}
              title="Toggle AI Brain, Stages & Documents panel"
            >
              <IconBrain size={14} />
              <span>Brain &amp; Stages</span>
            </button>
          </div>
        </div>

        <div className="ai-env-canvas">
          <div className="ai-env-welcome">
            <div className="ai-env-brand-mark">
              <OutvisIcon size={26} />
            </div>
            <h1 className="ai-env-greeting">What are we researching today?</h1>
            <p className="ai-env-sub">
              Ask about any NSE/BSE stock, attach a financial PDF, or run a Deep Scan.
            </p>

            <div className="ai-env-starter-grid">
              {STARTER_PROMPTS.map((item) => (
                <button
                  key={item.title}
                  type="button"
                  className="ai-env-starter-card"
                  onClick={() => {
                    if (item.mode === "scan") {
                      setResearchMode("scan");
                      setPrompt(item.prompt);
                      textareaRef.current?.focus();
                    } else {
                      setPrompt(item.prompt);
                      textareaRef.current?.focus();
                    }
                  }}
                >
                  <strong>{item.title}</strong>
                  <span>{item.prompt}</span>
                </button>
              ))}
            </div>

            {researchMode === "scan" && (
              <section className="ai-env-scan-panel" aria-label="Deep Multi-Stock Scan parameters">
                <div className="ai-env-scan-header">
                  <strong>Deep Multi-Stock Scan Parameters</strong>
                  <span className="small muted">Whole-share INR sizing &amp; multi-stage verification</span>
                </div>

                <div className="grid-3">
                  <div className="field">
                    <label htmlFor="env-capital">Capital (INR)</label>
                    <input
                      id="env-capital"
                      className="input tabular"
                      inputMode="decimal"
                      value={capital}
                      onChange={(e) => setCapital(e.target.value)}
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="env-horizon">Horizon</label>
                    <div className="row" style={{ gap: 6 }}>
                      <input
                        id="env-horizon"
                        className="input tabular"
                        style={{ width: 84 }}
                        inputMode="numeric"
                        value={horizonValue}
                        onChange={(e) => setHorizonValue(e.target.value)}
                      />
                      <select
                        className="select"
                        value={horizonUnit}
                        onChange={(e) =>
                          setHorizonUnit(e.target.value as ResearchRequest["horizon"]["unit"])
                        }
                        aria-label="Horizon unit"
                      >
                        <option value="calendar_day">Days</option>
                        <option value="trading_session">Sessions</option>
                        <option value="month">Months</option>
                        <option value="year">Years</option>
                      </select>
                    </div>
                  </div>
                  <div className="field">
                    <label htmlFor="env-risk">Risk</label>
                    <select
                      id="env-risk"
                      className="select"
                      value={risk}
                      onChange={(e) =>
                        setRisk(e.target.value as NonNullable<ResearchRequest["risk"]>)
                      }
                    >
                      <option value="low">Low</option>
                      <option value="moderate">Moderate</option>
                      <option value="high">High</option>
                    </select>
                  </div>
                </div>

                <div className="checkbox-grid">
                  {ALL_ASSET_TYPES.map((type) => (
                    <label key={type} className="checkbox-pill">
                      <input
                        type="checkbox"
                        checked={assetTypes.includes(type)}
                        onChange={() => toggleAssetType(type)}
                      />
                      <span>{ASSET_TYPE_LABELS[type]}</span>
                    </label>
                  ))}
                </div>
              </section>
            )}
          </div>
        </div>

        {/* Bottom Docked Gemini/ChatGPT-Style Composer */}
        <div className="ai-env-composer-dock">
          <div className="ai-env-composer-box">
            {error && (
              <div className="banner banner-negative" role="alert" style={{ padding: "8px 12px", fontSize: 12.5 }}>
                <span>{error}</span>
              </div>
            )}

            {attachedDocs.length > 0 && (
              <section className="ai-env-doc-strip" aria-label="Attached local documents">
                {attachedDocs.map((doc) => (
                  <div key={doc.id} className="ai-env-doc-chip">
                    <IconFileText size={13} style={{ color: "var(--accent)", flexShrink: 0 }} />
                    <div className="ai-env-doc-meta">
                      <strong>{doc.name}</strong>
                      <span>{doc.previewNote}</span>
                    </div>
                    <button
                      type="button"
                      className="ai-env-doc-remove"
                      onClick={() => removeDoc(doc.id)}
                      aria-label={`Remove ${doc.name}`}
                    >
                      <IconX size={12} />
                    </button>
                  </div>
                ))}
              </section>
            )}

            <textarea
              ref={textareaRef}
              className="ai-env-textarea"
              value={prompt}
              onChange={(e) => {
                setPrompt(e.target.value);
                if (error) setError(null);
              }}
              onInput={(e) => {
                const el = e.currentTarget;
                el.style.height = "auto";
                el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
              }}
              onKeyDown={handleKeyDown}
              placeholder={
                researchMode === "scan"
                  ? "Optional: sector focus, exclusions, or thesis notes…"
                  : "Ask about any Indian stock, ETF, mutual fund, or attach a PDF…"
              }
              rows={1}
            />

            <div className="ai-env-composer-actions">
              <div className="row" style={{ gap: 8 }}>
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  accept=".pdf,.txt,.csv,.md,.json"
                  onChange={handleFilePick}
                  className="sr-only"
                  aria-label="Upload PDF or document from your computer"
                />
                <button
                  type="button"
                  className="ai-env-attach-btn"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={docLoading}
                >
                  <IconPaperclip size={14} />
                  <span>{docLoading ? "Reading…" : "Attach PDF / Doc"}</span>
                </button>
              </div>

              <button
                type="button"
                className="ai-env-send-btn"
                onClick={() => submitResearch()}
                disabled={submitting}
                aria-label="Send research prompt"
              >
                <span>
                  {submitting
                    ? "Starting…"
                    : researchMode === "scan"
                      ? "Run Scan"
                      : "Send"}
                </span>
                <IconArrowUp size={14} />
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Right AI Brain, Stages & Documents Inspector */}
      {brainOpen && (
        <aside className="ai-env-brain-drawer" aria-label="AI Brain and research pipeline">
          <div className="ai-env-brain-header">
            <div className="row" style={{ gap: 7 }}>
              <IconBrain size={15} style={{ color: "var(--accent)" }} />
              <strong style={{ fontSize: 13 }}>AI Brain &amp; Pipeline</strong>
            </div>
            <button
              type="button"
              className="btn btn-sm btn-ghost"
              onClick={() => setBrainOpen(false)}
              aria-label="Hide Brain panel"
            >
              <IconX size={14} />
            </button>
          </div>

          <div className="ai-env-brain-section">
            <div className="ai-env-section-label">
              <IconCpu size={12} />
              <span>Execution Stages</span>
            </div>
            <ol className="ai-env-stage-list">
              {STAGE_ORDER.map((stage, idx) => (
                <li key={stage} className="ai-env-stage-item">
                  <span className="ai-env-stage-num">{idx + 1}</span>
                  <span>{stage.replace(/_/g, " ")}</span>
                </li>
              ))}
            </ol>
          </div>

          <div className="ai-env-brain-section">
            <div className="ai-env-section-label">
              <IconFileText size={12} />
              <span>Uploaded Documents ({attachedDocs.length})</span>
            </div>
            {attachedDocs.length === 0 ? (
              <p className="small muted">
                No files attached yet. Use <strong>Upload PDF / Doc</strong> in the composer to attach annual reports, filings, or CSVs from your PC.
              </p>
            ) : (
              <div className="stack" style={{ gap: 6 }}>
                {attachedDocs.map((d) => (
                  <div key={d.id} className="ai-env-brain-doc">
                    <strong>{d.name}</strong>
                    <span>
                      {formatFileSize(d.sizeBytes)} · {d.previewNote}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </aside>
      )}
    </div>
  );
}
