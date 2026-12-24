"use client";

import { AnimatePresence } from "motion/react";
import * as m from "motion/react-m";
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
  const [showAdvanced, setShowAdvanced] = useState(!studio);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isUpstoxLive = mode === "live" && health?.data_provider === "upstox";

  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const p = params.get("prompt");
    const iid = params.get("instrumentId");
    const iname = params.get("name");
    const iex = params.get("exchange");
    if (iid) {
      setInstrumentIds(iid);
      setSelectedContext({ instrumentId: iid, name: iname || iid, exchange: iex || "" });
    }
    if (p) {
      setInstructions(p);
      setRunDeepScan(false);
    }
  }, []);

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

    const trimmedCapital = capital.trim();
    if (!/^\d+(\.\d{1,2})?$/.test(trimmedCapital) || Number(trimmedCapital) <= 0) {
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
      capital_inr: trimmedCapital,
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

    return (
      <form onSubmit={handleSubmit} className="stack-lg" noValidate>
        {/* Distinct Entry Point Chooser: Quick Question vs Structured Allocation */}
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
            aria-selected={!runDeepScan}
            onClick={() => {
              setRunDeepScan(false);
              setShowAdvanced(false);
              setError(null);
            }}
            className="card"
            style={{
              textAlign: "left",
              padding: "14px 16px",
              cursor: "pointer",
              borderColor: !runDeepScan ? "var(--accent)" : "var(--border)",
              background: !runDeepScan ? "var(--accent-soft)" : "var(--bg-surface)",
            }}
          >
            <strong style={{ display: "block", fontSize: 14, color: "var(--text-primary)" }}>
              Quick Stock Question
            </strong>
            <span className="small muted">
              Input: plain-English question · Output: grounded price check &amp; risk summary.
            </span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={runDeepScan}
            onClick={() => {
              setRunDeepScan(true);
              setShowAdvanced(true);
              setError(null);
            }}
            className="card"
            style={{
              textAlign: "left",
              padding: "14px 16px",
              cursor: "pointer",
              borderColor: runDeepScan ? "var(--accent)" : "var(--border)",
              background: runDeepScan ? "var(--accent-soft)" : "var(--bg-surface)",
            }}
          >
            <strong style={{ display: "block", fontSize: 14, color: "var(--text-primary)" }}>
              Structured Allocation Scan
            </strong>
            <span className="small muted">
              Input: INR budget &amp; horizon · Output: whole-share ranking, residual cash &amp; report.
            </span>
          </button>
        </div>

        {selectedContext && (
          <div className="banner banner-info" style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
            <span>
              <strong>Selected stock:</strong> {selectedContext.name}
              {selectedContext.exchange ? ` (${selectedContext.exchange})` : ""} ·{" "}
              <span className="mono">{selectedContext.instrumentId}</span>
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

        <div className="composer-shell">
          <label htmlFor="studio-instructions" className="sr-only">
            Describe your research objective
          </label>
          <textarea
            id="studio-instructions"
            className="composer-prompt-area"
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
            placeholder={
              runDeepScan
                ? "Optional instructions for your allocation scan — e.g. Focus on NSE large-cap equities within INR 5,000…"
                : "Ask about any Indian stock — e.g. What is the current Reliance Industries price and key risks?"
            }
          />

          <div className="composer-constraints-bar">
            <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
              {runDeepScan ? (
                <>
                  <span className="badge badge-neutral tabular">{formatInr(capital)}</span>
                  <span className="badge badge-neutral tabular">
                    {horizonValue} {horizonUnit.replace("_", " ")}
                  </span>
                  <span className="badge badge-neutral" style={{ textTransform: "capitalize" }}>{risk} risk</span>
                </>
              ) : (
                <span className="small muted">Grounded in local data-rights policy · cites saved evidence</span>
              )}
            </div>

            <button type="submit" className="btn btn-primary" disabled={submitting}>
              <span>{submitting ? "Opening…" : runDeepScan ? "Run Allocation Scan" : "Ask AI"}</span>
              <IconArrowRight size={15} />
            </button>
          </div>
        </div>

        {runDeepScan && (
          <div className="row" style={{ justifyContent: "center", gap: 8, flexWrap: "wrap" }}>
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
        )}

        <AnimatePresence initial={false}>
          {showAdvanced && (
            <m.section
              key="structured-constraints"
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              style={{ overflow: "hidden" }}
              className="card stack-lg"
              aria-label="Structured research constraints"
            >
            <div className="card-header" style={{ marginBottom: 0 }}>
              <div>
                <h2>Scan Criteria</h2>
                <p className="small muted">
                  Set your INR budget, holding horizon, and risk level.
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
              {isUpstoxLive && (
                <span className="small muted">
                  Live Upstox mode supports Indian Equities, ETFs, and Commodity ETFs. Open-ended mutual fund NAV scenarios are available in Demo mode.
                </span>
              )}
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
                  <option value="expected_return">Expected return</option>
                  <option value="probability_positive">Probability positive</option>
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

            <details open={Boolean(selectedContext)}>
              <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: 13, color: "var(--accent)" }}>
                Optional: Specific Companies, Exclusions &amp; Title
              </summary>
              <div className="stack" style={{ marginTop: 12, gap: 12 }}>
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
                <div className="grid-3">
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
                </div>
              </div>
            </details>
          </m.section>
          )}
        </AnimatePresence>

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
              Supports cash equities, ETFs, and commodity ETFs. Broad discovery quotes the cash catalog and fetches
              daily history for at most 20 affordable instruments in canonical-ID order with deterministic ranking.
              Mutual-fund NAV and sector filtering are currently unsupported and fail explicitly.
            </span>
          </div>
        )}

        <div className="row-between small muted" style={{ padding: "0 4px" }}>
          <span>
            {mode === "demo"
              ? "Runs locally using canonical G0 synthetic fixtures (no live market calls)."
              : health?.persistence === "postgresql"
                ? `Idempotent submission persisted to PostgreSQL (DATA_PROVIDER=${health.data_provider}, MODEL_PROVIDER=${health.model_provider}).`
                : "Idempotent submission via /api/v1/sessions/{id}/runs."}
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
