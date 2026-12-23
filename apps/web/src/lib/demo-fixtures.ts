import type {
  AssetSeries,
  AssetType,
  CandidateDecision,
  EvidenceRef,
  Portfolio,
  PortfolioValuation,
  ResearchReport,
  Run,
  RunEvent,
  RunStatus,
  Session,
} from "@/api/client-wrapper/types";

export const DEMO_SESSION_ID = "00000000-0000-0000-0000-000000000001";
export const DEMO_RUN_ID = "00000000-0000-0000-0000-000000000002";
export const DEMO_PORTFOLIO_ID = "00000000-0000-0000-0000-000000000003";
export const DEMO_ENTRY_ID = "00000000-0000-0000-0000-000000000004";
export const DEMO_AS_OF = "2026-12-21T10:00:00Z";

export interface DemoInstrumentMeta {
  instrument_id: string;
  name: string;
  asset_type: AssetType;
  currency: string;
  active: boolean;
  latest_price_inr: string;
  unit_label: string;
  lot_size: string;
  minimum_purchase_inr: string | null;
  status: "ok" | "stale" | "missing";
  sector: string;
  change_label: string;
  change_dir: "up" | "down" | "flat";
  benchmark_label?: string;
  vehicle_note?: string;
  metrics: Array<{ label: string; value: string; hint?: string }>;
  thesis: string;
  risks: string[];
  catalysts: string[];
  invalidation: string;
}

export const DEMO_INSTRUMENTS: DemoInstrumentMeta[] = [
  {
    instrument_id: "EQ-A",
    name: "Synthetic EQ-A",
    asset_type: "equity",
    currency: "INR",
    active: true,
    latest_price_inr: "900",
    unit_label: "Share",
    lot_size: "1",
    minimum_purchase_inr: null,
    status: "ok",
    sector: "Industrial (Synthetic)",
    change_label: "+0.11%",
    change_dir: "up",
    metrics: [
      { label: "Latest quote", value: "INR 900.00", hint: "Synthetic as-of quote" },
      { label: "4-day close change", value: "+3.00", hint: "897 -> 900 (synthetic)" },
      { label: "Lot size", value: "1 share" },
      { label: "P/E (TTM)", value: "Unavailable", hint: "Not supplied in G0 baseline" },
      { label: "ROE", value: "Unavailable", hint: "Not supplied in G0 baseline" },
      { label: "Source freshness", value: "Fresh (fixture)" },
    ],
    thesis: "Passes all G0 hard filters (active, INR 900 fits INR 5,000 budget, fresh quote). Selected at 4 shares in the canonical synthetic allocation alongside 1 share of EQ-D.",
    risks: ["Synthetic fixture data only; does not represent a real listed company.", "Fundamental filings and valuation ratios are unavailable in G0 baseline."],
    catalysts: ["Pending authorized live filing ingestion in DATA lane.", "Pending quantitative ranking model in QUANT lane."],
    invalidation: "Fixture quote becomes stale, inactive, or minimum cost exceeds budget.",
  },
  {
    instrument_id: "EQ-B",
    name: "Synthetic EQ-B",
    asset_type: "equity",
    currency: "INR",
    active: true,
    latest_price_inr: "6000",
    unit_label: "Share",
    lot_size: "1",
    minimum_purchase_inr: null,
    status: "ok",
    sector: "Financials (Synthetic)",
    change_label: "-0.33%",
    change_dir: "down",
    metrics: [
      { label: "Latest quote", value: "INR 6,000.00" },
      { label: "Disposition", value: "Excluded (Budget)" },
      { label: "Lot size", value: "1 share" },
      { label: "P/B ratio", value: "Unavailable" },
      { label: "Source freshness", value: "Fresh (fixture)" },
    ],
    thesis: "Active equity with a fresh quote, but excluded by the HARD_FILTER stage because one whole share (INR 6,000) exceeds the INR 5,000 research budget.",
    risks: ["Minimum whole-share cost exceeds allocated capital."],
    catalysts: ["Becomes eligible only if research capital increases above INR 6,010 (including synthetic INR 10 fee)."],
    invalidation: "Budget constraint relaxed.",
  },
  {
    instrument_id: "EQ-C",
    name: "Synthetic EQ-C",
    asset_type: "equity",
    currency: "INR",
    active: false,
    latest_price_inr: "400",
    unit_label: "Share",
    lot_size: "1",
    minimum_purchase_inr: null,
    status: "ok",
    sector: "Materials (Synthetic)",
    change_label: "0.00%",
    change_dir: "flat",
    metrics: [
      { label: "Latest quote", value: "INR 400.00" },
      { label: "Trading status", value: "Inactive" },
      { label: "Disposition", value: "Excluded (NOT_TRADABLE)" },
      { label: "Source freshness", value: "Fresh (fixture)" },
    ],
    thesis: "Hard-excluded at HARD_FILTER because the instrument master marks EQ-C inactive (`NOT_TRADABLE`).",
    risks: ["Illiquid / inactive instrument cannot be executed."],
    catalysts: ["None while inactive."],
    invalidation: "Instrument status changes to active in authoritative master.",
  },
  {
    instrument_id: "EQ-D",
    name: "Synthetic EQ-D",
    asset_type: "equity",
    currency: "INR",
    active: true,
    latest_price_inr: "1200",
    unit_label: "Share",
    lot_size: "1",
    minimum_purchase_inr: null,
    status: "ok",
    sector: "Consumer (Synthetic)",
    change_label: "+0.42%",
    change_dir: "up",
    metrics: [
      { label: "Latest quote", value: "INR 1,200.00" },
      { label: "Lot size", value: "1 share" },
      { label: "Disposition", value: "Eligible" },
      { label: "P/E (TTM)", value: "Unavailable" },
      { label: "Source freshness", value: "Fresh (fixture)" },
    ],
    thesis: "Passes all G0 hard filters. Included at 1 share in the canonical synthetic allocation (EQ-A x4 + EQ-D x1 = INR 4,820 incl. fees, cash left INR 180).",
    risks: ["Synthetic demonstration record; no investment prediction."],
    catalysts: ["Pending real filings and quantitative factor coverage."],
    invalidation: "Quote drops outside freshness SLA or exceeds residual budget.",
  },
  {
    instrument_id: "EQ-E",
    name: "Synthetic EQ-E",
    asset_type: "equity",
    currency: "INR",
    active: true,
    latest_price_inr: "500",
    unit_label: "Share",
    lot_size: "1",
    minimum_purchase_inr: null,
    status: "stale",
    sector: "Technology (Synthetic)",
    change_label: "Stale",
    change_dir: "flat",
    metrics: [
      { label: "Latest quote", value: "INR 500.00 (stale)" },
      { label: "Disposition", value: "Data limited (STALE_QUOTE)" },
      { label: "Lot size", value: "1 share" },
      { label: "Source freshness", value: "Stale" },
    ],
    thesis: "Withheld from ranking/allocation because its fixture observation status is `stale` (`STALE_QUOTE`). Kept visible so data gaps remain transparent.",
    risks: ["Stale pricing invalidates affordability and return assumptions."],
    catalysts: ["Fresh observation restores eligibility for re-evaluation."],
    invalidation: "New fresh quote ingested before run cutoff.",
  },
  {
    instrument_id: "ETF-A",
    name: "Synthetic ETF-A",
    asset_type: "etf",
    currency: "INR",
    active: true,
    latest_price_inr: "110",
    unit_label: "ETF Unit",
    lot_size: "1",
    minimum_purchase_inr: null,
    status: "ok",
    sector: "Broad Market Index (Synthetic)",
    change_label: "+0.92%",
    change_dir: "up",
    benchmark_label: "Synthetic Index Benchmark",
    vehicle_note: "Exchange-traded fund quoted in INR. Underlying NAV and tracking difference require DATA integration.",
    metrics: [
      { label: "Market quote", value: "INR 110.00" },
      { label: "iNAV / NAV", value: "Unavailable", hint: "Pending live ETF feed" },
      { label: "Tracking error", value: "Unavailable" },
      { label: "Expense ratio", value: "Unavailable" },
      { label: "Lot size", value: "1 unit" },
    ],
    thesis: "Representative ETF fixture demonstrating OHLC candle rendering and exchange-traded unit semantics.",
    risks: ["Premium/discount to iNAV cannot be verified in synthetic G0 mode."],
    catalysts: ["Pending ETF NAV & tracking-difference observations."],
    invalidation: "Wide market-price vs NAV divergence when live feed is connected.",
  },
  {
    instrument_id: "MF-A",
    name: "Synthetic MF-A",
    asset_type: "open_end_fund",
    currency: "INR",
    active: true,
    latest_price_inr: "250",
    unit_label: "Fund Unit (NAV)",
    lot_size: "1",
    minimum_purchase_inr: "100",
    status: "ok",
    sector: "Open-Ended Scheme (Synthetic)",
    change_label: "+0.40%",
    change_dir: "up",
    metrics: [
      { label: "Latest NAV", value: "INR 250.00" },
      { label: "Minimum purchase", value: "INR 100.00" },
      { label: "Plan / Option", value: "Unavailable", hint: "Scheme/plan/option fields empty in G0" },
      { label: "Exit load", value: "Unavailable" },
      { label: "Expense ratio", value: "Unavailable" },
    ],
    thesis: "Open-ended mutual fund fixture. Renders NAV line series strictly (never fabricated OHLC candles). Future applicable NAV is unknown until allotment.",
    risks: ["Allotment NAV differs from latest published NAV.", "Scheme plan (Direct/Regular) and option (Growth/IDCW) must be confirmed in live data."],
    catalysts: ["Pending AMFI NAV and scheme master integration."],
    invalidation: "Fund closes subscription or minimum purchase exceeds budget.",
  },
  {
    instrument_id: "GOLD-A",
    name: "Synthetic GOLD-A",
    asset_type: "commodity_etf",
    currency: "INR",
    active: true,
    latest_price_inr: "75",
    unit_label: "ETF Unit",
    lot_size: "1",
    minimum_purchase_inr: null,
    status: "ok",
    sector: "Gold Commodity ETF (Synthetic)",
    change_label: "+0.67%",
    change_dir: "up",
    benchmark_label: "Gold Reference Benchmark (separate input — unavailable in G0)",
    vehicle_note: "Investable vehicle is this INR commodity ETF. Underlying commodity spot/benchmark series is a separate research input.",
    metrics: [
      { label: "Vehicle quote (INR)", value: "INR 75.00" },
      { label: "Underlying spot ref", value: "Unavailable", hint: "Separate benchmark input" },
      { label: "Tracking diff", value: "Unavailable" },
      { label: "Currency", value: "INR" },
    ],
    thesis: "Demonstrates commodity exposure via an eligible ETF vehicle while keeping underlying spot/benchmark clearly separated.",
    risks: ["Currency (USD/INR) and ETF premium/discount affect realized tracking."],
    catalysts: ["Pending separate spot benchmark & ETF NAV ingestion."],
    invalidation: "Excessive tracking drift or illiquidity.",
  },
  {
    instrument_id: "GOLD-F",
    name: "Synthetic GOLD-F",
    asset_type: "commodity_fund",
    currency: "INR",
    active: true,
    latest_price_inr: "25",
    unit_label: "FoF Unit (NAV)",
    lot_size: "1",
    minimum_purchase_inr: "100",
    status: "ok",
    sector: "Gold Fund of Funds (Synthetic)",
    change_label: "+0.81%",
    change_dir: "up",
    benchmark_label: "Gold Reference Benchmark (separate input — unavailable in G0)",
    vehicle_note: "Investable vehicle is this INR Fund of Funds (NAV series only, never OHLC). Distinct from underlying commodity benchmark.",
    metrics: [
      { label: "Vehicle NAV (INR)", value: "INR 25.00" },
      { label: "Minimum purchase", value: "INR 100.00" },
      { label: "Underlying spot ref", value: "Unavailable" },
      { label: "FoF expense layer", value: "Unavailable" },
    ],
    thesis: "Commodity Fund of Funds fixture demonstrating fractional NAV-based purchase semantics and NAV-only chart display.",
    risks: ["Layered fund expenses and allotment NAV uncertainty."],
    catalysts: ["Pending AMFI scheme data and benchmark series."],
    invalidation: "Underlying ETF suspension or mandate change.",
  },
];

export const DEMO_SERIES: Record<string, AssetSeries> = {
  "EQ-A": {
    instrument_id: "EQ-A",
    series_type: "candles",
    as_of: DEMO_AS_OF,
    synthetic: true,
    nav: [],
    candles: [
      { timestamp: "2026-12-18T10:00:00Z", open: "896", high: "898", low: "895", close: "897", volume: "1000" },
      { timestamp: "2026-12-19T10:00:00Z", open: "897", high: "899", low: "896", close: "898", volume: "1000" },
      { timestamp: "2026-12-20T10:00:00Z", open: "898", high: "900", low: "897", close: "899", volume: "1000" },
      { timestamp: "2026-12-21T10:00:00Z", open: "899", high: "901", low: "898", close: "900", volume: "1000" },
    ],
  },
  "EQ-B": {
    instrument_id: "EQ-B",
    series_type: "candles",
    as_of: DEMO_AS_OF,
    synthetic: true,
    nav: [],
    candles: [
      { timestamp: "2026-12-18T10:00:00Z", open: "6020", high: "6040", low: "5995", close: "6015", volume: "420" },
      { timestamp: "2026-12-19T10:00:00Z", open: "6015", high: "6030", low: "5990", close: "6020", volume: "390" },
      { timestamp: "2026-12-20T10:00:00Z", open: "6020", high: "6025", low: "5980", close: "6005", volume: "450" },
      { timestamp: "2026-12-21T10:00:00Z", open: "6005", high: "6018", low: "5988", close: "6000", volume: "410" },
    ],
  },
  "EQ-C": {
    instrument_id: "EQ-C",
    series_type: "candles",
    as_of: DEMO_AS_OF,
    synthetic: true,
    nav: [],
    candles: [
      { timestamp: "2026-12-18T10:00:00Z", open: "400", high: "400", low: "400", close: "400", volume: "0" },
      { timestamp: "2026-12-19T10:00:00Z", open: "400", high: "400", low: "400", close: "400", volume: "0" },
      { timestamp: "2026-12-21T10:00:00Z", open: "400", high: "400", low: "400", close: "400", volume: "0" },
    ],
  },
  "EQ-D": {
    instrument_id: "EQ-D",
    series_type: "candles",
    as_of: DEMO_AS_OF,
    synthetic: true,
    nav: [],
    candles: [
      { timestamp: "2026-12-18T10:00:00Z", open: "1188", high: "1196", low: "1184", close: "1192", volume: "760" },
      { timestamp: "2026-12-19T10:00:00Z", open: "1192", high: "1199", low: "1190", close: "1195", volume: "810" },
      { timestamp: "2026-12-20T10:00:00Z", open: "1195", high: "1201", low: "1191", close: "1195", volume: "690" },
      { timestamp: "2026-12-21T10:00:00Z", open: "1195", high: "1204", low: "1193", close: "1200", volume: "880" },
    ],
  },
  "EQ-E": {
    instrument_id: "EQ-E",
    series_type: "candles",
    as_of: DEMO_AS_OF,
    synthetic: true,
    nav: [],
    candles: [
      { timestamp: "2026-12-14T10:00:00Z", open: "498", high: "502", low: "495", close: "500", volume: "540" },
      { timestamp: "2026-12-15T10:00:00Z", open: "500", high: "504", low: "497", close: "500", volume: "320" },
    ],
  },
  "ETF-A": {
    instrument_id: "ETF-A",
    series_type: "candles",
    as_of: DEMO_AS_OF,
    synthetic: true,
    nav: [],
    candles: [
      { timestamp: "2026-12-18T10:00:00Z", open: "107.5", high: "108.4", low: "107.2", close: "108.0", volume: "2400" },
      { timestamp: "2026-12-19T10:00:00Z", open: "108.0", high: "109.1", low: "107.8", close: "108.6", volume: "2150" },
      { timestamp: "2026-12-20T10:00:00Z", open: "108.6", high: "109.5", low: "108.3", close: "109.0", volume: "2600" },
      { timestamp: "2026-12-21T10:00:00Z", open: "109.0", high: "110.4", low: "108.9", close: "110.0", volume: "2850" },
    ],
  },
  "MF-A": {
    instrument_id: "MF-A",
    series_type: "nav",
    as_of: DEMO_AS_OF,
    synthetic: true,
    candles: [],
    nav: [
      { timestamp: "2026-12-18T10:00:00Z", nav: "247" },
      { timestamp: "2026-12-19T10:00:00Z", nav: "248" },
      { timestamp: "2026-12-20T10:00:00Z", nav: "249" },
      { timestamp: "2026-12-21T10:00:00Z", nav: "250" },
    ],
  },
  "GOLD-A": {
    instrument_id: "GOLD-A",
    series_type: "candles",
    as_of: DEMO_AS_OF,
    synthetic: true,
    nav: [],
    candles: [
      { timestamp: "2026-12-18T10:00:00Z", open: "73.4", high: "74.0", low: "73.1", close: "73.8", volume: "1800" },
      { timestamp: "2026-12-19T10:00:00Z", open: "73.8", high: "74.5", low: "73.6", close: "74.2", volume: "1950" },
      { timestamp: "2026-12-20T10:00:00Z", open: "74.2", high: "74.8", low: "74.0", close: "74.5", volume: "1720" },
      { timestamp: "2026-12-21T10:00:00Z", open: "74.5", high: "75.2", low: "74.3", close: "75.0", volume: "2100" },
    ],
  },
  "GOLD-F": {
    instrument_id: "GOLD-F",
    series_type: "nav",
    as_of: DEMO_AS_OF,
    synthetic: true,
    candles: [],
    nav: [
      { timestamp: "2026-12-18T10:00:00Z", nav: "24.2" },
      { timestamp: "2026-12-19T10:00:00Z", nav: "24.5" },
      { timestamp: "2026-12-20T10:00:00Z", nav: "24.8" },
      { timestamp: "2026-12-21T10:00:00Z", nav: "25.0" },
    ],
  },
};

export const DEMO_EVIDENCE: Record<string, EvidenceRef> = {
  "evidence-EQ-A": {
    evidence_id: "evidence-EQ-A",
    source_id: "synthetic",
    source_url: null,
    artifact_id: "fixture-EQ-A",
    digest: "da6695b6dec319ef32890f05594f9685b64e965625c7a7d13bca3fed0f4b963e",
    locator: "synthetic quote",
    instrument_id: "EQ-A",
    available_at: DEMO_AS_OF,
    retrieved_at: DEMO_AS_OF,
    rights: { source_id: "synthetic", terms_uri: null, policy_version: "1", local_storage: true, local_model: true, hosted_model: false, owner_display: true, export: false },
  },
  "evidence-EQ-B": {
    evidence_id: "evidence-EQ-B",
    source_id: "synthetic",
    source_url: null,
    artifact_id: "fixture-EQ-B",
    digest: "63c839d887bbe0712f74482ca3b71f81cc4f32320856c836e9acaf81dd15e2a4",
    locator: "synthetic quote",
    instrument_id: "EQ-B",
    available_at: DEMO_AS_OF,
    retrieved_at: DEMO_AS_OF,
    rights: { source_id: "synthetic", terms_uri: null, policy_version: "1", local_storage: true, local_model: true, hosted_model: false, owner_display: true, export: false },
  },
  "evidence-EQ-C": {
    evidence_id: "evidence-EQ-C",
    source_id: "synthetic",
    source_url: null,
    artifact_id: "fixture-EQ-C",
    digest: "7df3e7c5124adb31ee0adee2a4190c0b33456c8c1e6a14b583dabf1092611b55",
    locator: "synthetic quote",
    instrument_id: "EQ-C",
    available_at: DEMO_AS_OF,
    retrieved_at: DEMO_AS_OF,
    rights: { source_id: "synthetic", terms_uri: null, policy_version: "1", local_storage: true, local_model: true, hosted_model: false, owner_display: true, export: false },
  },
  "evidence-EQ-D": {
    evidence_id: "evidence-EQ-D",
    source_id: "synthetic",
    source_url: null,
    artifact_id: "fixture-EQ-D",
    digest: "b89366bd70a7dde86566f4b4db38530c5e606c6f98fe0902066e3b4c84458c3d",
    locator: "synthetic quote",
    instrument_id: "EQ-D",
    available_at: DEMO_AS_OF,
    retrieved_at: DEMO_AS_OF,
    rights: { source_id: "synthetic", terms_uri: null, policy_version: "1", local_storage: true, local_model: true, hosted_model: false, owner_display: true, export: false },
  },
  "evidence-EQ-E": {
    evidence_id: "evidence-EQ-E",
    source_id: "synthetic",
    source_url: null,
    artifact_id: "fixture-EQ-E",
    digest: "93504b34611a34c9b34aa495a1413ab4a7c3465c0df2c0453cb3275ab4f1bcb2",
    locator: "synthetic quote",
    instrument_id: "EQ-E",
    available_at: DEMO_AS_OF,
    retrieved_at: DEMO_AS_OF,
    rights: { source_id: "synthetic", terms_uri: null, policy_version: "1", local_storage: true, local_model: true, hosted_model: false, owner_display: true, export: false },
  },
  "evidence-ETF-A": {
    evidence_id: "evidence-ETF-A",
    source_id: "synthetic",
    source_url: null,
    artifact_id: "fixture-ETF-A",
    digest: "91ec37f54cc7d36eac77819b6e17ccdc0cd364394e5262e2cefe64844f4dcc2c",
    locator: "synthetic quote",
    instrument_id: "ETF-A",
    available_at: DEMO_AS_OF,
    retrieved_at: DEMO_AS_OF,
    rights: { source_id: "synthetic", terms_uri: null, policy_version: "1", local_storage: true, local_model: true, hosted_model: false, owner_display: true, export: false },
  },
  "evidence-MF-A": {
    evidence_id: "evidence-MF-A",
    source_id: "synthetic",
    source_url: null,
    artifact_id: "fixture-MF-A",
    digest: "ff4578737dabbc6561fde0d06193849964dc7fe3bae3ed86f479a3a4d65bcddb",
    locator: "synthetic nav",
    instrument_id: "MF-A",
    available_at: DEMO_AS_OF,
    retrieved_at: DEMO_AS_OF,
    rights: { source_id: "synthetic", terms_uri: null, policy_version: "1", local_storage: true, local_model: true, hosted_model: false, owner_display: true, export: false },
  },
  "evidence-GOLD-A": {
    evidence_id: "evidence-GOLD-A",
    source_id: "synthetic",
    source_url: null,
    artifact_id: "fixture-GOLD-A",
    digest: "3d9edd24523b32685b2e5f22bcd8afea7334b712c96b3aef5f7e9d95ede66de3",
    locator: "synthetic quote",
    instrument_id: "GOLD-A",
    available_at: DEMO_AS_OF,
    retrieved_at: DEMO_AS_OF,
    rights: { source_id: "synthetic", terms_uri: null, policy_version: "1", local_storage: true, local_model: true, hosted_model: false, owner_display: true, export: false },
  },
  "evidence-GOLD-F": {
    evidence_id: "evidence-GOLD-F",
    source_id: "synthetic",
    source_url: null,
    artifact_id: "fixture-GOLD-F",
    digest: "b7e0368f9639c485664c995e4279c2f3e5951d1196ca39d53148f17bc5262ceb",
    locator: "synthetic nav",
    instrument_id: "GOLD-F",
    available_at: DEMO_AS_OF,
    retrieved_at: DEMO_AS_OF,
    rights: { source_id: "synthetic", terms_uri: null, policy_version: "1", local_storage: true, local_model: true, hosted_model: false, owner_display: true, export: false },
  },
};

export const DEMO_CANDIDATES: CandidateDecision[] = [
  { instrument_id: "EQ-A", eligible: true, evidence_ids: ["evidence-EQ-A"], price_inr: "900", rank: null, reason_code: "ELIGIBLE", score: null, stage: "HARD_FILTER", status: "eligible" },
  { instrument_id: "EQ-D", eligible: true, evidence_ids: ["evidence-EQ-D"], price_inr: "1200", rank: null, reason_code: "ELIGIBLE", score: null, stage: "HARD_FILTER", status: "eligible" },
  { instrument_id: "EQ-B", eligible: false, evidence_ids: ["evidence-EQ-B"], price_inr: "6000", rank: null, reason_code: "MINIMUM_COST_EXCEEDS_BUDGET", score: null, stage: "HARD_FILTER", status: "excluded" },
  { instrument_id: "EQ-C", eligible: false, evidence_ids: ["evidence-EQ-C"], price_inr: "400", rank: null, reason_code: "NOT_TRADABLE", score: null, stage: "HARD_FILTER", status: "excluded" },
  { instrument_id: "EQ-E", eligible: false, evidence_ids: ["evidence-EQ-E"], price_inr: "500", rank: null, reason_code: "STALE_QUOTE", score: null, stage: "HARD_FILTER", status: "data_limited" },
];

export const DEMO_SEEDED_SESSION: Session = {
  id: DEMO_SESSION_ID,
  title: "INR 5,000 · 30d Indian Equities (Synthetic)",
  created_at: DEMO_AS_OF,
};

export const DEMO_SEEDED_RUN: Run = {
  id: DEMO_RUN_ID,
  session_id: DEMO_SESSION_ID,
  stage: "PUBLISH",
  status: "COMPLETE",
  synthetic: true,
  version: 1,
  request: {
    allow_cash: true,
    as_of: DEMO_AS_OF,
    asset_types: ["equity"],
    budget: {
      max_model_calls: 40,
      max_model_tokens: 48000,
      max_provider_calls: 250,
      paid_inr: "0.00",
      wall_limit_seconds: 3600,
    },
    capital_inr: "5000.00",
    excluded_instruments: [],
    horizon: { unit: "calendar_day", value: 30 },
    instructions: "Canonical G0 golden equity screening fixture (INR 5,000, 30 calendar days, synthetic buy fee INR 10 per instrument).",
    instrument_ids: [],
    max_loss_inr: null,
    maximum_positions: 3,
    objective: "risk_adjusted_opportunity",
    parent_run_id: null,
    risk: "moderate",
    sectors: [],
  },
};

export const DEMO_SEEDED_REPORT: ResearchReport = {
  run_id: DEMO_RUN_ID,
  version: 1,
  as_of: DEMO_AS_OF,
  outcome: "FIXTURE",
  synthetic: true,
  claims: [],
  limitations: ["Synthetic fixture only; no investment prediction."],
  candidates: DEMO_CANDIDATES,
  allocation: {
    capital_inr: "5000.00",
    cash_left_inr: "180.00",
    method: "synthetic_fixture_only",
    synthetic: true,
    positions: [
      { instrument_id: "EQ-A", quantity: "4", price_inr: "900", cost_inr: "3600", fees_inr: "10" },
      { instrument_id: "EQ-D", quantity: "1", price_inr: "1200", cost_inr: "1200", fees_inr: "10" },
    ],
  },
};

export const DEMO_SEEDED_EVENTS: RunEvent[] = [
  {
    run_id: DEMO_RUN_ID,
    seq: 1,
    event_type: "run.admitted",
    committed_at: DEMO_AS_OF,
    payload: { stage: "ADMIT", status: "QUEUED" },
  },
  {
    run_id: DEMO_RUN_ID,
    seq: 2,
    event_type: "screen.completed",
    committed_at: DEMO_AS_OF,
    payload: { count: 5 },
  },
  {
    run_id: DEMO_RUN_ID,
    seq: 3,
    event_type: "report.fixture_published",
    committed_at: DEMO_AS_OF,
    payload: { version: 1, synthetic: true },
  },
];

export const DEMO_PORTFOLIO: Portfolio = {
  id: DEMO_PORTFOLIO_ID,
  title: "Synthetic portfolio",
};

export const DEMO_GOLDEN_VALUATION: PortfolioValuation = {
  as_of: DEMO_AS_OF,
  cost_basis_inr: "3630",
  market_value_inr: "3700",
  realized_pnl_inr: "0",
  unrealized_pnl_inr: "70",
  synthetic: true,
};

export interface DemoSubagentSample {
  id: string;
  role: string;
  scope: string;
  status: "completed" | "running" | "waiting" | "blocked";
  obligations: string;
  attempts: number;
  evidenceIds: string[];
}

export const DEMO_SUBAGENT_SAMPLES: DemoSubagentSample[] = [
  {
    id: "sa-evidence-1",
    role: "Evidence Auditor",
    scope: "EQ-A, EQ-D quotes & rights",
    status: "completed",
    obligations: "2/2 verified",
    attempts: 1,
    evidenceIds: ["evidence-EQ-A", "evidence-EQ-D"],
  },
  {
    id: "sa-freshness-1",
    role: "Data Freshness Checker",
    scope: "EQ-E stale quote check",
    status: "blocked",
    obligations: "0/1 fresh",
    attempts: 1,
    evidenceIds: ["evidence-EQ-E"],
  },
  {
    id: "sa-allocation-1",
    role: "Constraint Verifier",
    scope: "INR 5,000 budget & fees",
    status: "completed",
    obligations: "3/3 checked",
    attempts: 1,
    evidenceIds: ["evidence-EQ-A", "evidence-EQ-B", "evidence-EQ-D"],
  },
];

export const DEMO_OUTCOME_SCENARIOS: Array<{
  key: string;
  label: string;
  status: RunStatus;
  outcome: string;
  summary: string;
}> = [
  { key: "complete", label: "Complete (Fixture)", status: "COMPLETE", outcome: "FIXTURE", summary: "Standard INR 5,000 golden equity screening report." },
  { key: "partial", label: "Partial Coverage", status: "PARTIAL", outcome: "PARTIAL", summary: "Completed with EQ-E quote marked stale (data gap retained)." },
  { key: "waiting_input", label: "Waiting Input", status: "WAITING_INPUT", outcome: "PENDING", summary: "Ambiguous instruction needs owner confirmation before execution." },
  { key: "blocked_data", label: "Source Blocked", status: "BLOCKED_DATA", outcome: "BLOCKED", summary: "Required provider entitlement is unavailable or revoked." },
  { key: "budget_paused", label: "Budget Paused", status: "BUDGET_PAUSED", outcome: "PAUSED", summary: "Wall-time or model-call budget limit reached safely." },
  { key: "paused", label: "Paused", status: "PAUSED", outcome: "PAUSED", summary: "Paused by owner; completed checkpoints remain intact." },
  { key: "cancelled", label: "Cancelled", status: "CANCELLED", outcome: "CANCELLED", summary: "Cancelled by owner. Artifacts remain inspectable." },
  { key: "failed", label: "Failed", status: "FAILED", outcome: "FAILED", summary: "Unrecoverable runtime fault recorded with diagnostic details." },
  { key: "no_eligible", label: "No Eligible", status: "COMPLETE", outcome: "NO_ELIGIBLE", summary: "Valid completed run: zero instruments satisfied hard constraints." },
  { key: "no_edge", label: "No Edge", status: "COMPLETE", outcome: "NO_EDGE", summary: "Valid completed run: evidence did not justify deploying cash." },
];
