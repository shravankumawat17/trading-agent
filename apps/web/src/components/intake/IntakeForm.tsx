"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { createIdempotencyKey, parseApiError } from "@/api/client-wrapper/errors";
import type { AssetType, ResearchRequest } from "@/api/client-wrapper/types";
import { IconArrowRight } from "@/components/ui/Icons";
import { demoAdapter } from "@/lib/demo-adapter";
import { ASSET_TYPE_LABELS } from "@/lib/format";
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
    label: "INR 5,000 · 30d Equities (Golden)",
    capital: "5000.00",
    horizon: "30",
    unit: "calendar_day",
    assetTypes: ["equity"],
    risk: "moderate",
    instructions: "Evaluate INR 5,000 for 30 calendar days across Indian cash equities with moderate risk.",
  },
  {
    label: "INR 10,000 · ETF + Gold ETF",
    capital: "10000.00",
    horizon: "90",
    unit: "calendar_day",
    assetTypes: ["etf", "commodity_etf"],
    risk: "moderate",
    instructions: "Compare broad ETF vs Gold ETF exposure using synthetic fixture records.",
  },
  {
    label: "INR 2,500 · Mutual Fund (NAV)",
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
  existingSessionId,
  parentRunId,
}: {
  compact?: boolean;
  existingSessionId?: string;
  parentRunId?: string;
}) {
  const router = useRouter();
  const { mode, refreshSessions } = useWorkspace();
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
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleAssetType = (type: AssetType) => {
    setAssetTypes((prev) =>
      prev.includes(type) ? prev.filter((item) => item !== type) : [...prev, type],
    );
  };

  const applyPreset = (p: (typeof PRESETS)[number]) => {
    setTitle(p.label);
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
      as_of: "2026-12-21T10:00:00Z",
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

  return (
    <form onSubmit={handleSubmit} className="stack-lg" noValidate>
      {!compact && (
        <div className="stack" style={{ gap: 6 }}>
          <span className="small muted" style={{ fontWeight: 600 }}>
            Synthetic fixture presets
          </span>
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
            <option value="income_and_stability">Income & stability</option>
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
