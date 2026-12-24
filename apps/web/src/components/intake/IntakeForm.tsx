"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { createIdempotencyKey, parseApiError } from "@/api/client-wrapper/errors";
import type { AssetType, ResearchRequest } from "@/api/client-wrapper/types";
import { IconArrowRight } from "@/components/ui/Icons";
import { demoAdapter } from "@/lib/demo-adapter";
import { ASSET_TYPE_LABELS, formatInr } from "@/lib/format";
import { useWorkspace } from "@/lib/workspace-context";

const ALL_ASSET_TYPES: AssetType[] = [
  "equity",
  "etf",
  "open_end_fund",
  "commodity_etf",
  "commodity_fund",
];

const PRESETS: Array<{
  label: string;
  capital: string;
  horizon: string;
  unit: ResearchRequest["horizon"]["unit"];
  assetTypes: AssetType[];
  risk: NonNullable<ResearchRequest["risk"]>;
  instructions: string;
}> = [
  {
    label: "₹5,000 · 30d Equities",
    capital: "5000.00",
    horizon: "30",
    unit: "calendar_day",
    assetTypes: ["equity"],
    risk: "moderate",
    instructions: "Evaluate INR 5,000 for 30 calendar days across Indian cash equities with moderate risk.",
  },
  {
    label: "₹10,000 · ETF + Gold ETF",
    capital: "10000.00",
    horizon: "90",
    unit: "calendar_day",
    assetTypes: ["etf", "commodity_etf"],
    risk: "moderate",
    instructions: "Compare broad ETF vs Gold ETF exposure using synthetic fixture records.",
  },
  {
    label: "₹2,500 · Mutual Fund (NAV)",
    capital: "2500.00",
    horizon: "6",
    unit: "month",
    assetTypes: ["open_end_fund"],
    risk: "low",
    instructions: "Inspect open-ended mutual fund NAV series and minimum purchase rules.",
  },
];

export function IntakeForm({
  compact = false,
  studio = false,
  existingSessionId,
  parentRunId,
}: {
  compact?: boolean;
  studio?: boolean;
  existingSessionId?: string;
  parentRunId?: string;
}) {
  const router = useRouter();
  const { mode, health, refreshSessions } = useWorkspace();
  const [title, setTitle] = useState("INR 5,000 Equity Research");
  const [capital, setCapital] = useState("5000.00");
  const [horizonValue, setHorizonValue] = useState("30");
  const [horizonUnit, setHorizonUnit] = useState<ResearchRequest["horizon"]["unit"]>("calendar_day");
  const [assetTypes, setAssetTypes] = useState<AssetType[]>(["equity"]);
  const [objective, setObjective] = useState<NonNullable<ResearchRequest["objective"]>>("risk_adjusted_opportunity");
  const [risk, setRisk] = useState<NonNullable<ResearchRequest["risk"]>>("moderate");
  const [sectors, setSectors] = useState("");
  const [exclusions, setExclusions] = useState("");
  const [instrumentIds, setInstrumentIds] = useState("");
  const [maxPositions, setMaxPositions] = useState("3");
  const [instructions, setInstructions] = useState("");
  const [selectedContext, setSelectedContext] = useState<{
    instrumentId: string;
    name: string;
    exchange: string;
  } | null>(null);
  const [runDeepScan, setRunDeepScan] = useState(!studio);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isUpstoxLive = mode === "live" && health?.data_provider === "upstox";

  useEffect(() => {
    if (typeof window === "undefined") return;
    const syncFromUrl = () => {
      const params = new URLSearchParams(window.location.search);
      const p = params.get("prompt");
      const iid = params.get("instrumentId");
      const iname = params.get("name");
      const iex = params.get("exchange");
      const urlMode = params.get("mode");
      if (iid) {
        setInstrumentIds(iid);
        setSelectedContext({ instrumentId: iid, name: iname || iid, exchange: iex || "" });
      }
      if (p) {
        setInstructions(p);
      }
      if (studio) {
        if (urlMode === "scan") {
          setRunDeepScan(true);
        } else if (urlMode === "ask" || p) {
          setRunDeepScan(false);
        }
      }
    };
    syncFromUrl();
    window.addEventListener("popstate", syncFromUrl);
    return () => window.removeEventListener("popstate", syncFromUrl);
  }, [studio]);

  const switchStudioMode = (nextScan: boolean) => {
    setRunDeepScan(nextScan);
    setError(null);
    if (typeof window !== "undefined" && studio) {
      const url = new URL(window.location.href);
      url.searchParams.set("mode", nextScan ? "scan" : "ask");
      window.history.pushState({}, "", url.toString());
    }
  };

  // Immediate inline validation for structured scan
  const trimmedCapital = capital.trim();
  const capitalError =
    trimmedCapital.length > 0 && (!/^\d+(\.\d{1,2})?$/.test(trimmedCapital) || Number(trimmedCapital) <= 0)
      ? "Enter a positive INR amount (e.g. 5000 or 5000.00)."
      : null;
  const hvNum = Number(horizonValue);
  const horizonError =
    horizonValue.trim().length > 0 && (!Number.isInteger(hvNum) || hvNum <= 0)
      ? "Horizon must be a positive whole number."
      : null;
  const categoriesError =
    assetTypes.length === 0 ? "Select at least one investment category." : null;

  const toggleAssetType = (type: AssetType) => {
    setAssetTypes((prev) =>
      prev.includes(type) ? prev.filter((item) => item !== type) : [...prev, type],
    );
  };

  const applyPreset = (p: (typeof PRESETS)[number]) => {
    setTitle(p.label.replace("₹", "INR "));
    setCapital(p.capital);
    setHorizonValue(p.horizon);
    setHorizonUnit(p.unit);
    setAssetTypes(p.assetTypes);
    setRisk(p.risk);
    setInstructions(p.instructions);
    setError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (studio && !runDeepScan && !existingSessionId && !parentRunId) {
      const promptText = instructions.trim();
      if (!promptText) {
        setError("Enter a stock question or research prompt to ask AI.");
        return;
      }
      setSubmitting(true);
      try {
        if (mode === "demo") {
          const session = demoAdapter.createSession(promptText.slice(0, 60));
          demoAdapter.postMessage(session.id, promptText);
          await refreshSessions();
          router.push(`/sessions/${encodeURIComponent(session.id)}`);
          return;
        }
        const client = createApiClient();
        const sRes = await client.POST("/api/v1/sessions", {
          params: { header: { "Idempotency-Key": createIdempotencyKey("session") } },
          body: { title: promptText.slice(0, 64) },
        });
        if (!sRes.data) {
          const parsed = parseApiError(sRes.error, sRes.response.status);
          setError(`${parsed.code}: ${parsed.message}`);
          return;
        }
        await refreshSessions();
        router.push(
          `/sessions/${encodeURIComponent(sRes.data.id)}?autochat=${encodeURIComponent(promptText)}`,
        );
        return;
      } catch (err) {
        const parsed = parseApiError(err, 0);
        setError(`${parsed.code}: ${parsed.message}`);
      } finally {
        setSubmitting(false);
      }
      return;
    }

    const trimmedCap = capital.trim();
    if (!/^\d+(\.\d{1,2})?$/.test(trimmedCap) || Number(trimmedCap) <= 0) {
      setError("Enter a valid positive INR capital amount (up to 2 decimal places).");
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
      objective,
      risk,
      sectors: sectors.split(",").map((s) => s.trim()).filter(Boolean),
      excluded_instruments: exclusions.split(",").map((s) => s.trim()).filter(Boolean),
      instrument_ids: instrumentIds.split(",").map((s) => s.trim()).filter(Boolean),
      maximum_positions: Math.max(1, Math.min(20, Number(maxPositions) || 3)),
      instructions: instructions.trim(),
      parent_run_id: parentRunId ?? null,
      as_of: mode === "demo" ? "2026-12-21T10:00:00Z" : new Date().toISOString(),
    };

    setSubmitting(true);
    try {
      if (mode === "demo") {
        const session = existingSessionId
          ? { id: existingSessionId }
          : demoAdapter.createSession(title.trim() || "Untitled research");
        const run = demoAdapter.createRun(session.id, requestBody);
        await refreshSessions();
        router.push(`/sessions/${encodeURIComponent(session.id)}/runs/${encodeURIComponent(run.id)}`);
        return;
      }

      const client = createApiClient();
      let sessionId = existingSessionId;
      if (!sessionId) {
        const sRes = await client.POST("/api/v1/sessions", {
          params: { header: { "Idempotency-Key": createIdempotencyKey("session") } },
          body: { title: title.trim() || "Untitled research" },
        });
        if (!sRes.data) {
          const parsed = parseApiError(sRes.error, sRes.response.status);
          setError(`${parsed.code}: ${parsed.message}`);
          return;
        }
        sessionId = sRes.data.id;
      }

      const rRes = await client.POST("/api/v1/sessions/{session_id}/runs", {
        params: {
          path: { session_id: sessionId },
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
      router.push(`/sessions/${encodeURIComponent(sessionId)}/runs/${encodeURIComponent(rRes.data.id)}`);
    } catch (err) {
      const parsed = parseApiError(err, 0);
      setError(`${parsed.code}: ${parsed.message}`);
    } finally {
      setSubmitting(false);
    }
  };

  if (studio) {
    const visiblePresets = isUpstoxLive
      ? PRESETS.filter((p) => !p.assetTypes.includes("open_end_fund"))
      : PRESETS;

    const unitLabel =
      horizonUnit === "calendar_day"
        ? Number(horizonValue) === 1 ? "calendar day" : "calendar days"
        : horizonUnit === "trading_session"
          ? Number(horizonValue) === 1 ? "trading session" : "trading sessions"
          : horizonUnit === "month"
            ? Number(horizonValue) === 1 ? "month" : "months"
            : Number(horizonValue) === 1 ? "year" : "years";

    const selectedCategoryLabels = assetTypes.map((t) => ASSET_TYPE_LABELS[t]).join(", ") || "None selected";

    return (
      <form onSubmit={handleSubmit} className="stack-lg" noValidate>
        {/* Distinct Entry Point Chooser: Ask about a stock vs Find investment options */}
        <div
          role="tablist"
          aria-label="Choose research mode"
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
            gap: 10,
          }}
        >
          <button
            type="button"
            role="tab"
            id="tab-ask-stock"
            aria-selected={!runDeepScan}
            aria-controls="panel-ask-stock"
            onClick={() => switchStudioMode(false)}
            className="card"
            style={{
              textAlign: "left",
              padding: "14px 16px",
              cursor: "pointer",
              borderColor: !runDeepScan ? "var(--accent)" : "var(--border)",
              background: !runDeepScan ? "var(--accent-soft)" : "var(--bg-surface)",
            }}
          >
            <strong style={{ display: "block", fontSize: 14, color: "var(--text-primary)", marginBottom: 3 }}>
              Ask about a stock
            </strong>
            <span className="small muted">
              Ask a plain-English question for a quick price check, key risks, and cited evidence.
            </span>
          </button>

          <button
            type="button"
            role="tab"
            id="tab-find-options"
            aria-selected={runDeepScan}
            aria-controls="panel-find-options"
            onClick={() => switchStudioMode(true)}
            className="card"
            style={{
              textAlign: "left",
              padding: "14px 16px",
              cursor: "pointer",
              borderColor: runDeepScan ? "var(--accent)" : "var(--border)",
              background: runDeepScan ? "var(--accent-soft)" : "var(--bg-surface)",
            }}
          >
            <strong style={{ display: "block", fontSize: 14, color: "var(--text-primary)", marginBottom: 3 }}>
              Find investment options
            </strong>
            <span className="small muted">
              Set your INR budget, horizon, and risk to rank eligible options and compute a whole-share split.
            </span>
          </button>
        </div>

        {selectedContext && (
          <div
            className="banner banner-info"
            style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}
          >
            <span>
              <strong>Selected company:</strong> {selectedContext.name}
              {selectedContext.exchange ? ` (${selectedContext.exchange})` : ""}
            </span>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => {
                setSelectedContext(null);
                setInstrumentIds("");
              }}
            >
              Clear selection
            </button>
          </div>
        )}

        {!runDeepScan ? (
          <div id="panel-ask-stock" role="tabpanel" aria-labelledby="tab-ask-stock" className="stack">
            <div className="composer-shell">
              <label htmlFor="studio-instructions" className="sr-only">
                Ask about a stock
              </label>
              <textarea
                id="studio-instructions"
                className="composer-prompt-area"
                value={instructions}
                onChange={(e) => {
                  setInstructions(e.target.value);
                  if (error) setError(null);
                }}
                placeholder="Ask about any Indian stock — e.g. What is the current Reliance Industries price and key risks?"
              />

              <div className="composer-constraints-bar">
                <span className="small muted">Grounded in local data-rights policy · cites saved evidence</span>
                <button type="submit" className="btn btn-primary" disabled={submitting}>
                  <span>{submitting ? "Opening…" : "Ask AI"}</span>
                  <IconArrowRight size={15} />
                </button>
              </div>
            </div>
          </div>
        ) : (
          <div id="panel-find-options" role="tabpanel" aria-labelledby="tab-find-options" className="stack-lg">
            <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
              <span className="small muted" style={{ fontWeight: 600 }}>Quick presets:</span>
              {visiblePresets.map((p) => (
                <button
                  key={p.label}
                  type="button"
                  className="filter-pill"
                  onClick={() => applyPreset(p)}
                >
                  {mode === "demo" ? `Demo: ${p.label}` : p.label}
                </button>
              ))}
            </div>

            {/* Step 1: Core Criteria BEFORE Review & Submit */}
            <section className="card stack-lg" aria-label="Step 1: Investment criteria">
              <div className="card-header" style={{ marginBottom: 0 }}>
                <div>
                  <h2>1. Investment Criteria</h2>
                  <p className="small muted">
                    Enter your INR budget, holding horizon, eligible categories, and risk preference.
                  </p>
                </div>
              </div>

              <div className="grid-3">
                <div className="field">
                  <label htmlFor="capital-inr">Capital (INR)</label>
                  <input
                    id="capital-inr"
                    className="input tabular"
                    inputMode="decimal"
                    value={capital}
                    aria-invalid={Boolean(capitalError)}
                    aria-describedby={capitalError ? "capital-error" : undefined}
                    onChange={(e) => {
                      setCapital(e.target.value);
                      if (error) setError(null);
                    }}
                    required
                  />
                  {capitalError && (
                    <span id="capital-error" className="small" style={{ color: "var(--neg-fg)" }} role="alert">
                      {capitalError}
                    </span>
                  )}
                </div>

                <div className="field">
                  <label htmlFor="horizon-value">Horizon value</label>
                  <input
                    id="horizon-value"
                    className="input tabular"
                    inputMode="numeric"
                    value={horizonValue}
                    aria-invalid={Boolean(horizonError)}
                    aria-describedby={horizonError ? "horizon-error" : undefined}
                    onChange={(e) => {
                      setHorizonValue(e.target.value);
                      if (error) setError(null);
                    }}
                    required
                  />
                  {horizonError && (
                    <span id="horizon-error" className="small" style={{ color: "var(--neg-fg)" }} role="alert">
                      {horizonError}
                    </span>
                  )}
                </div>

                <div className="field">
                  <label htmlFor="horizon-unit">Horizon unit</label>
                  <select
                    id="horizon-unit"
                    className="select"
                    value={horizonUnit}
                    onChange={(e) => setHorizonUnit(e.target.value as ResearchRequest["horizon"]["unit"])}
                  >
                    <option value="calendar_day">Calendar days</option>
                    <option value="trading_session">Trading sessions</option>
                    <option value="month">Months</option>
                    <option value="year">Years</option>
                  </select>
                </div>
              </div>

              <fieldset className="field" style={{ border: "none", padding: 0, margin: 0 }}>
                <legend style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)", marginBottom: 6 }}>
                  Investment categories
                </legend>
                <div className="checkbox-grid">
                  {ALL_ASSET_TYPES.map((type) => {
                    const unsupportedLive = isUpstoxLive && (type === "open_end_fund" || type === "commodity_fund");
                    return (
                      <label
                        key={type}
                        className="checkbox-pill"
                        style={unsupportedLive ? { opacity: 0.5, cursor: "not-allowed" } : undefined}
                        title={unsupportedLive ? "Mutual fund NAV is not supported by Upstox live data; available in Demo mode." : undefined}
                      >
                        <input
                          type="checkbox"
                          disabled={unsupportedLive}
                          checked={!unsupportedLive && assetTypes.includes(type)}
                          onChange={() => {
                            if (!unsupportedLive) toggleAssetType(type);
                          }}
                        />
                        <span>{ASSET_TYPE_LABELS[type]}</span>
                      </label>
                    );
                  })}
                </div>
                {categoriesError && (
                  <span className="small" style={{ color: "var(--neg-fg)" }} role="alert">
                    {categoriesError}
                  </span>
                )}
                {isUpstoxLive && (
                  <span className="small muted">
                    Live Upstox mode supports Indian Equities, ETFs, and Commodity ETFs. Open-ended mutual fund NAV scenarios are available in Demo mode.
                  </span>
                )}
              </fieldset>

              <div className="grid-3">
                <div className="field">
                  <label htmlFor="risk-tolerance">Risk preference</label>
                  <select
                    id="risk-tolerance"
                    className="select"
                    value={risk}
                    onChange={(e) => setRisk(e.target.value as NonNullable<ResearchRequest["risk"]>)}
                  >
                    <option value="low">Low</option>
                    <option value="moderate">Moderate</option>
                    <option value="high">High</option>
                  </select>
                </div>

                <div className="field">
                  <label htmlFor="objective">Objective</label>
                  <select
                    id="objective"
                    className="select"
                    value={objective}
                    onChange={(e) => setObjective(e.target.value as NonNullable<ResearchRequest["objective"]>)}
                  >
                    <option value="risk_adjusted_opportunity">Risk-adjusted opportunity</option>
                    <option value="capital_preservation">Capital preservation</option>
                    <option value="expected_return">Expected return</option>
                    <option value="probability_positive">Probability positive</option>
                  </select>
                </div>

                <div className="field">
                  <label htmlFor="max-positions">Maximum positions</label>
                  <input
                    id="max-positions"
                    className="input tabular"
                    type="number"
                    min={1}
                    max={20}
                    value={maxPositions}
                    onChange={(e) => setMaxPositions(e.target.value)}
                  />
                </div>
              </div>
            </section>

            {/* Step 2: Optional Refinements & Free-Text Instructions */}
            <section className="card" aria-label="Step 2: Optional refinements">
              <details open={Boolean(selectedContext || instructions.trim() || exclusions.trim())}>
                <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: 14, color: "var(--text-primary)" }}>
                  2. Optional: Specific Company, Exclusions &amp; Instructions
                </summary>
                <div className="stack" style={{ marginTop: 14, gap: 14 }}>
                  <div className="field">
                    <label htmlFor="studio-instructions">Free-text research instructions (optional)</label>
                    <textarea
                      id="studio-instructions"
                      className="textarea"
                      rows={2}
                      value={instructions}
                      onChange={(e) => setInstructions(e.target.value)}
                      placeholder="e.g., Focus on liquid large-cap NSE equities within INR 5,000…"
                    />
                  </div>
                  <div className="grid-3">
                    <div className="field">
                      <label htmlFor="instrument-ids">Specific instruments (optional)</label>
                      <input
                        id="instrument-ids"
                        className="input"
                        value={instrumentIds}
                        onChange={(e) => setInstrumentIds(e.target.value)}
                        placeholder="e.g., eq:NSE:INE002A01018"
                      />
                    </div>
                    <div className="field">
                      <label htmlFor="exclusions">Exclude instruments (optional)</label>
                      <input
                        id="exclusions"
                        className="input"
                        value={exclusions}
                        onChange={(e) => setExclusions(e.target.value)}
                        placeholder="e.g., eq:NSE:..."
                      />
                    </div>
                    <div className="field">
                      <label htmlFor="sectors">Sector focus (optional)</label>
                      <input
                        id="sectors"
                        className="input"
                        disabled={isUpstoxLive}
                        value={isUpstoxLive ? "" : sectors}
                        onChange={(e) => setSectors(e.target.value)}
                        placeholder={isUpstoxLive ? "Unavailable in live Upstox mode" : "e.g., IT, Banking"}
                      />
                    </div>
                  </div>
                  <div className="field">
                    <label htmlFor="session-title">Research session title (optional)</label>
                    <input
                      id="session-title"
                      className="input"
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      placeholder="e.g., INR 5,000 Equity Research"
                    />
                  </div>
                </div>
              </details>
            </section>

            {/* Step 3: Concise Review Summary & Final Submit */}
            <section className="card stack" aria-label="Step 3: Review and run">
              <div className="row-between" style={{ flexWrap: "wrap", gap: 12 }}>
                <div className="stack" style={{ gap: 6 }}>
                  <h2 style={{ fontSize: 15 }}>3. Review Scan Summary</h2>
                  <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                    <span className="badge badge-neutral tabular">
                      {capitalError ? "Invalid budget" : formatInr(capital)}
                    </span>
                    <span className="badge badge-neutral tabular">
                      {horizonError ? "Invalid horizon" : `${horizonValue} ${unitLabel}`}
                    </span>
                    <span className="badge badge-neutral">{selectedCategoryLabels}</span>
                    <span className="badge badge-neutral" style={{ textTransform: "capitalize" }}>
                      {risk} risk
                    </span>
                    {selectedContext && (
                      <span className="badge badge-info">Focus: {selectedContext.name}</span>
                    )}
                  </div>
                </div>

                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={submitting || Boolean(capitalError || horizonError || categoriesError)}
                >
                  <span>{submitting ? "Starting Scan…" : "Run Allocation Scan"}</span>
                  <IconArrowRight size={15} />
                </button>
              </div>
            </section>
          </div>
        )}

        {error && (
          <div className="banner banner-negative" role="alert">
            <strong>Request could not be submitted</strong>
            <span>{error}</span>
          </div>
        )}

        {isUpstoxLive && (
          <div className="banner banner-info" role="status">
            <strong>Live Upstox acquisition scope</strong>
            <span>
              Supports cash equities, ETFs, and commodity ETFs. Broad discovery screens the eligible cash universe with
              batched quotes, then fetches daily history for up to 20 affordable candidates prioritized by explicit
              selection, featured liquid names, quote freshness, and capital headroom. Mutual-fund NAV and sector
              filtering are currently unsupported and fail explicitly.
            </span>
          </div>
        )}

        <div className="row-between small muted" style={{ padding: "0 4px", flexWrap: "wrap", gap: 8 }}>
          <span>
            {mode === "demo"
              ? "Runs locally using canonical G0 synthetic fixtures (no live market calls)."
              : health?.persistence === "postgresql"
                ? "Idempotent submission persisted to local PostgreSQL."
                : "Idempotent submission via local research API."}
          </span>
          <Link href="/settings" style={{ fontWeight: 600 }}>
            Change data mode →
          </Link>
        </div>
      </form>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="stack-lg" noValidate>
      {!compact && (
        <div className="filter-pills">
          {PRESETS.map((p) => (
            <button
              key={p.label}
              type="button"
              className="filter-pill"
              onClick={() => applyPreset(p)}
            >
              {p.label}
            </button>
          ))}
        </div>
      )}

      {!existingSessionId && (
        <div className="field">
          <label htmlFor="session-title">Research title</label>
          <input
            id="session-title"
            className="input"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g., INR 5,000 Equity Research"
          />
        </div>
      )}

      <div className="grid-3">
        <div className="field">
          <label htmlFor="capital-inr">Capital (INR)</label>
          <input
            id="capital-inr"
            className="input tabular"
            inputMode="decimal"
            value={capital}
            onChange={(e) => setCapital(e.target.value)}
            required
          />
        </div>

        <div className="field">
          <label htmlFor="horizon-value">Horizon value</label>
          <input
            id="horizon-value"
            className="input tabular"
            inputMode="numeric"
            value={horizonValue}
            onChange={(e) => setHorizonValue(e.target.value)}
            required
          />
        </div>

        <div className="field">
          <label htmlFor="horizon-unit">Horizon unit</label>
          <select
            id="horizon-unit"
            className="select"
            value={horizonUnit}
            onChange={(e) => setHorizonUnit(e.target.value as ResearchRequest["horizon"]["unit"])}
          >
            <option value="calendar_day">Calendar days</option>
            <option value="trading_session">Trading sessions</option>
            <option value="month">Months</option>
            <option value="year">Years</option>
          </select>
        </div>
      </div>

      <fieldset className="field" style={{ border: "none", padding: 0, margin: 0 }}>
        <legend style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)", marginBottom: 6 }}>
          Asset categories
        </legend>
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
      </fieldset>

      <div className="grid-3">
        <div className="field">
          <label htmlFor="objective">Objective</label>
          <select
            id="objective"
            className="select"
            value={objective}
            onChange={(e) => setObjective(e.target.value as NonNullable<ResearchRequest["objective"]>)}
          >
            <option value="risk_adjusted_opportunity">Risk-adjusted opportunity</option>
            <option value="capital_preservation">Capital preservation</option>
            <option value="momentum_short_horizon">Short-horizon momentum</option>
            <option value="income_and_stability">Income &amp; stability</option>
          </select>
        </div>

        <div className="field">
          <label htmlFor="risk-tolerance">Risk tolerance</label>
          <select
            id="risk-tolerance"
            className="select"
            value={risk}
            onChange={(e) => setRisk(e.target.value as NonNullable<ResearchRequest["risk"]>)}
          >
            <option value="low">Low</option>
            <option value="moderate">Moderate</option>
            <option value="high">High</option>
          </select>
        </div>

        <div className="field">
          <label htmlFor="max-positions">Maximum positions</label>
          <input
            id="max-positions"
            className="input tabular"
            type="number"
            min={1}
            max={20}
            value={maxPositions}
            onChange={(e) => setMaxPositions(e.target.value)}
          />
        </div>
      </div>

      {!compact && (
        <div className="grid-3">
          <div className="field">
            <label htmlFor="sectors">Sector focus (optional)</label>
            <input
              id="sectors"
              className="input"
              value={sectors}
              onChange={(e) => setSectors(e.target.value)}
              placeholder="e.g., IT, Banking"
            />
          </div>
          <div className="field">
            <label htmlFor="instrument-ids">Specific instruments (optional)</label>
            <input
              id="instrument-ids"
              className="input"
              value={instrumentIds}
              onChange={(e) => setInstrumentIds(e.target.value)}
              placeholder="e.g., EQ-A, EQ-D"
            />
          </div>
          <div className="field">
            <label htmlFor="exclusions">Exclude instruments (optional)</label>
            <input
              id="exclusions"
              className="input"
              value={exclusions}
              onChange={(e) => setExclusions(e.target.value)}
              placeholder="e.g., EQ-C"
            />
          </div>
        </div>
      )}

      <div className="field">
        <label htmlFor="instructions">Additional research instructions (optional)</label>
        <textarea
          id="instructions"
          className="textarea"
          value={instructions}
          onChange={(e) => setInstructions(e.target.value)}
          placeholder="Describe thesis constraints, liquidity needs, or specific questions…"
        />
      </div>

      {error && (
        <div className="banner banner-negative" role="alert">
          <strong>Request could not be submitted</strong>
          <span>{error}</span>
        </div>
      )}

      <div className="row-between">
        <span className="small muted">
          {mode === "demo"
            ? "Runs locally using canonical G0 synthetic fixtures (no live market calls)."
            : "Idempotent submission via /api/v1/sessions/{id}/runs."}
        </span>
        <button type="submit" className="btn btn-primary" disabled={submitting}>
          <span>{submitting ? "Submitting…" : existingSessionId ? "Start Revision Run" : "Start Research"}</span>
          <IconArrowRight size={15} />
        </button>
      </div>
    </form>
  );
}
