"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { createApiClient } from "@/api/client-wrapper/client";
import { createIdempotencyKey, parseApiError } from "@/api/client-wrapper/errors";
import type { AssetType, ResearchRequest } from "@/api/client-wrapper/types";
import { ASSET_TYPE_LABELS } from "@/lib/format";

const ALL_ASSET_TYPES: AssetType[] = ["equity", "etf", "open_end_fund", "commodity_etf", "commodity_fund"];

export function IntakeForm({ existingSessionId }: { existingSessionId?: string }) {
  const router = useRouter();
  const [title, setTitle] = useState("INR 5,000 One-Month Equity Research");
  const [capitalInr, setCapitalInr] = useState("5000.00");
  const [horizonValue, setHorizonValue] = useState("30");
  const [horizonUnit, setHorizonUnit] = useState<ResearchRequest["horizon"]["unit"]>("calendar_day");
  const [assetTypes, setAssetTypes] = useState<AssetType[]>(["equity"]);
  const [objective, setObjective] = useState<ResearchRequest["objective"]>("risk_adjusted_opportunity");
  const [risk, setRisk] = useState<ResearchRequest["risk"]>("moderate");
  const [sectors, setSectors] = useState("");
  const [excludedInstruments, setExcludedInstruments] = useState("");
  const [maxPositions, setMaxPositions] = useState("3");
  const [allowCash, setAllowCash] = useState(true);
  const [instructions, setInstructions] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleAsset = (kind: AssetType) => {
    setAssetTypes((prev) => (prev.includes(kind) ? prev.filter((item) => item !== kind) : [...prev, kind]));
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);

    const parsedCapital = Number(capitalInr);
    if (!Number.isFinite(parsedCapital) || parsedCapital <= 0) {
      setError("Enter a positive investment capital amount in INR.");
      return;
    }
    const parsedHorizon = Number.parseInt(horizonValue, 10);
    if (!Number.isFinite(parsedHorizon) || parsedHorizon <= 0 || parsedHorizon > 3650) {
      setError("Horizon must be a whole number between 1 and 3,650.");
      return;
    }
    if (assetTypes.length === 0) {
      setError("Select at least one asset category.");
      return;
    }

    setSubmitting(true);
    try {
      const client = createApiClient();
      let sessionId = existingSessionId;

      if (!sessionId) {
        const sessRes = await client.POST("/api/v1/sessions", {
          params: { header: { "Idempotency-Key": createIdempotencyKey("session") } },
          body: { title: title.trim() || "Untitled research session" },
        });
        if (!sessRes.data) {
          const parsed = parseApiError(sessRes.error, sessRes.response?.status ?? 0);
          setError(`${parsed.code}: ${parsed.message}`);
          return;
        }
        sessionId = sessRes.data.id;
      }

      const requestBody: ResearchRequest = {
        capital_inr: parsedCapital.toFixed(2),
        asset_types: assetTypes,
        horizon: { unit: horizonUnit, value: parsedHorizon },
        as_of: "2026-12-21T10:00:00Z",
        objective,
        risk,
        sectors: sectors
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        excluded_instruments: excludedInstruments
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        allow_cash: allowCash,
        maximum_positions: Math.max(1, Number.parseInt(maxPositions, 10) || 3),
        instructions: instructions.trim(),
      };

      const runRes = await client.POST("/api/v1/sessions/{session_id}/runs", {
        params: {
          path: { session_id: sessionId },
          header: { "Idempotency-Key": createIdempotencyKey("run") },
        },
        body: requestBody,
      });

      if (!runRes.data) {
        const parsed = parseApiError(runRes.error, runRes.response?.status ?? 0);
        setError(`${parsed.code}: ${parsed.message}`);
        return;
      }

      router.push(`/sessions/${encodeURIComponent(sessionId)}/runs/${encodeURIComponent(runRes.data.id)}`);
    } catch {
      setError("Network error while submitting request to the local backend.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form className="stack" onSubmit={handleSubmit} noValidate>
      {error && (
        <div className="banner banner-negative" role="alert">
          <strong>Request could not be submitted</strong>
          <span>{error}</span>
        </div>
      )}

      {!existingSessionId && (
        <div className="field">
          <label htmlFor="session-title">Session Title</label>
          <input
            id="session-title"
            className="input"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            maxLength={200}
            required
          />
        </div>
      )}

      <div className="grid-3">
        <div className="field">
          <label htmlFor="capital-inr">Capital (INR)</label>
          <input
            id="capital-inr"
            className="input tabular"
            type="number"
            step="0.01"
            min="1"
            value={capitalInr}
            onChange={(e) => setCapitalInr(e.target.value)}
            required
          />
        </div>

        <div className="field">
          <label htmlFor="horizon-value">Holding Horizon</label>
          <input
            id="horizon-value"
            className="input tabular"
            type="number"
            min="1"
            max="3650"
            value={horizonValue}
            onChange={(e) => setHorizonValue(e.target.value)}
            required
          />
        </div>

        <div className="field">
          <label htmlFor="horizon-unit">Horizon Unit</label>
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
          Permitted Asset Categories
        </legend>
        <div className="checkbox-grid">
          {ALL_ASSET_TYPES.map((kind) => (
            <label key={kind} className="checkbox-pill">
              <input type="checkbox" checked={assetTypes.includes(kind)} onChange={() => toggleAsset(kind)} />
              <span>{ASSET_TYPE_LABELS[kind]}</span>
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
            onChange={(e) => setObjective(e.target.value as ResearchRequest["objective"])}
          >
            <option value="risk_adjusted_opportunity">Risk-adjusted opportunity</option>
            <option value="expected_return">Expected return</option>
            <option value="capital_preservation">Capital preservation</option>
            <option value="probability_positive">Probability positive</option>
          </select>
        </div>

        <div className="field">
          <label htmlFor="risk">Risk Preference</label>
          <select
            id="risk"
            className="select"
            value={risk}
            onChange={(e) => setRisk(e.target.value as ResearchRequest["risk"])}
          >
            <option value="low">Low</option>
            <option value="moderate">Moderate</option>
            <option value="high">High</option>
          </select>
        </div>

        <div className="field">
          <label htmlFor="max-positions">Maximum Positions</label>
          <input
            id="max-positions"
            className="input tabular"
            type="number"
            min="1"
            max="20"
            value={maxPositions}
            onChange={(e) => setMaxPositions(e.target.value)}
          />
        </div>
      </div>

      <div className="grid-2">
        <div className="field">
          <label htmlFor="sectors">Sector Restrictions (optional, comma-separated)</label>
          <input
            id="sectors"
            className="input"
            placeholder="e.g. Banking, FMCG"
            value={sectors}
            onChange={(e) => setSectors(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="exclusions">Excluded Instruments (optional, comma-separated)</label>
          <input
            id="exclusions"
            className="input"
            placeholder="e.g. EQ-C"
            value={excludedInstruments}
            onChange={(e) => setExcludedInstruments(e.target.value)}
          />
        </div>
      </div>

      <div className="field">
        <label htmlFor="instructions">Additional Research Instructions (optional)</label>
        <textarea
          id="instructions"
          className="textarea"
          placeholder="Focus on catalysts, liquidity, or specific comparison criteria..."
          value={instructions}
          onChange={(e) => setInstructions(e.target.value)}
          maxLength={10000}
        />
      </div>

      <div className="row-between">
        <label className="checkbox-pill">
          <input type="checkbox" checked={allowCash} onChange={(e) => setAllowCash(e.target.checked)} />
          <span>Allow holding residual cash when evidence is weak</span>
        </label>
        <button type="submit" className="btn btn-primary" disabled={submitting}>
          {submitting ? "Submitting..." : existingSessionId ? "Start Revision Run" : "Start Research Run"}
        </button>
      </div>
    </form>
  );
}
