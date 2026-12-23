import type { AssetType, RunStatus, Stage } from "@/api/client-wrapper/types";

const inrFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/**
 * Formats a canonical backend Decimal string or number for INR display.
 * Never performs financial arithmetic; used purely for presentation.
 */
export function formatInr(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const num = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(num)) return String(value);
  return inrFormatter.format(num);
}

export function formatNumber(value: string | number | null | undefined, maxFraction = 4): string {
  if (value === null || value === undefined || value === "") return "—";
  const num = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(num)) return String(value);
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: maxFraction }).format(num);
}

export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Kolkata",
  }).format(d);
}

export function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat("en-IN", {
    day: "2-digit",
    month: "short",
    timeZone: "Asia/Kolkata",
  }).format(d);
}

export const ASSET_TYPE_LABELS: Record<AssetType, string> = {
  equity: "Indian Equity",
  etf: "ETF",
  open_end_fund: "Mutual Fund",
  commodity_etf: "Commodity ETF",
  commodity_fund: "Commodity Fund (FoF)",
};

export const STAGE_ORDER: Stage[] = [
  "ADMIT",
  "PLAN",
  "SNAPSHOT",
  "HARD_FILTER",
  "FEATURE_SCREEN",
  "DEEP_RESEARCH",
  "COMPARE",
  "ALLOCATE",
  "VERIFY",
  "PUBLISH",
];

export type Tone = "neutral" | "info" | "positive" | "warning" | "negative";

export function runStatusMeta(status: RunStatus): { label: string; tone: Tone; description: string } {
  switch (status) {
    case "QUEUED":
      return { label: "Queued", tone: "neutral", description: "Admitted and waiting for a worker lease." };
    case "RUNNING":
      return { label: "Running", tone: "info", description: "Durable research stages are actively executing." };
    case "WAITING_RETRY":
      return { label: "Waiting Retry", tone: "warning", description: "Transient failure; scheduled for bounded retry." };
    case "WAITING_INPUT":
      return { label: "Waiting Input", tone: "warning", description: "Ambiguous request requires owner clarification." };
    case "BLOCKED_DATA":
      return { label: "Source Blocked", tone: "negative", description: "Required data source is blocked or unentitled." };
    case "PAUSING":
      return { label: "Pausing", tone: "warning", description: "Pause requested; waiting for safe checkpoint." };
    case "PAUSED":
      return { label: "Paused", tone: "neutral", description: "Paused safely. Completed work is preserved." };
    case "BUDGET_PAUSED":
      return { label: "Budget Paused", tone: "warning", description: "Execution budget limit reached before completion." };
    case "CANCELLING":
      return { label: "Cancelling", tone: "warning", description: "Cancellation requested; draining active attempt." };
    case "CANCELLED":
      return { label: "Cancelled", tone: "neutral", description: "Cancelled by owner. Artifacts remain inspectable." };
    case "FAILED":
      return { label: "Failed", tone: "negative", description: "Run terminated with an unrecoverable error." };
    case "PARTIAL":
      return { label: "Partial", tone: "warning", description: "Completed with explicit data or evidence gaps." };
    case "COMPLETE":
      return { label: "Complete", tone: "positive", description: "All required stages finished and report committed." };
  }
}

export function candidateStatusMeta(status: string): { label: string; tone: Tone } {
  switch (status) {
    case "eligible":
      return { label: "Eligible", tone: "positive" };
    case "shortlisted":
      return { label: "Shortlisted", tone: "info" };
    case "excluded":
      return { label: "Excluded", tone: "negative" };
    case "data_limited":
      return { label: "Data limited", tone: "warning" };
    case "deferred":
      return { label: "Deferred", tone: "neutral" };
    default:
      return { label: status, tone: "neutral" };
  }
}

export function isCommodityAsset(assetId: string): boolean {
  return assetId.startsWith("GOLD-") || assetId.startsWith("SILVER-");
}

export function isFundAsset(assetId: string): boolean {
  return assetId.startsWith("MF-") || assetId === "GOLD-F";
}
