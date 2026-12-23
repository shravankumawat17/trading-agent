# Nemotron — financial intelligence, quantitative research and evaluation

Assigned harness: Oh My OpenAgent Native (OMO) | Assigned model: NVIDIA Nemotron (exact variant selected in harness) | Lane: QUANT

Read [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md), [original PRD](../01-product-requirements.md), [original TRD](../02-technical-requirements.md) sections 7, 9, 17–18 and 22–25, and financial portion of [research dossier](../04-research-evidence.md). Wait for Codex's G0 contract baseline.

## Part A. Product requirements

### A1. Outcome

Build the deterministic financial intelligence library behind screening, comparison, portfolio allocation and investment monitoring. For any supplied valid instrument snapshot and research constraints, return reproducible, traceable financial calculations and explainable decisions. The LLM may request these functions and interpret their outputs; the library does not depend on any reasoning model to compute economic facts.

The design supports short- and long-horizon research across Indian equity, ETF and open-ended mutual fund instruments, including commodity ETFs/FoFs. It identifies eligible investments, calculates appropriate features and peer metrics, compares feasible allocations and exposes uncertainty rather than inventing data or profit forecasts.

### A2. Functional requirements

| ID | Requirement |
|---|---|
| Q-01 | Implement canonical Decimal/paise-safe money, financial units and return calculations using G0 types. |
| Q-02 | Compute historical and technical analytics with transparent windows and missing-data policy. |
| Q-03 | Compute reproducible sector-aware fundamental and valuation metrics, fund and ETF indicators, commodity exposure features and peer benchmarks. |
| Q-04 | Apply deterministic asset eligibility, affordability, tradability, scheme restriction and horizon-specific soft screening; preserve reason codes and full candidate disposition. |
| Q-05 | Produce versioned explainable ranking with coverage and stable tie-breaking; accept verified event/sector evidence via typed inputs. |
| Q-06 | Compute conditional scenario analysis, downside and risk metrics, without presenting arbitrary probability or expected profit. |
| Q-07 | Evaluate feasible single/multi-asset allocations under INR budget, instrument lot/fractional constraints, costs and risk/concentration preferences. |
| Q-08 | Implement pure manual portfolio accounting and valuation kernels for purchases, sales, costs, distributions, corporate actions, current marks and P&L. |
| Q-09 | Implement point-in-time replay, baseline comparisons, calibration/forecast evaluation support and outcome metrics independently of model narrative. |
| Q-10 | Supply hand-computed golden fixtures and invariant tests for all asset types and integrated shared fixture. |

### A3. User stories

- As an investor with INR 5,000 for one month, I want to see why each security qualifies or fails after actual costs and constraints.
- As a researcher, I want a company compared with appropriate peers using precise time periods and sector-specific financial metrics.
- As a fund investor, I want NAV, terms, minimum, fund category and benchmark placed in context rather than equity-only indicators.
- As an investor, I want a feasible single or basket allocation and the downside assumptions in rupees.
- As an owner who records purchases elsewhere, I want actual unrealized and realized P&L to reconcile with the ledger.

### A4. Scope exclusions

Do not ingest real APIs, implement provider rights, own the database or API, control LLM prompts/agents, place trades or create UI. Codex wires engine services/endpoints and ledger persistence; DeepSeek supplies normalized facts. Do not make live financial recommendations during development. Start with deterministic baseline scores and scenario analysis. Statistical prediction is an experimental extension with evaluation gates.

## Part B. Technical requirements

### B1. Module interfaces and ownership

G0 defines the actual package names and data contracts. Expected paths: backend/src/research_app/quant/, screening/, assets/, evaluations/, and the designated pure calculation subtree under portfolio/. Codex owns portfolio ledger services, storage, routes and shared schemas.

Use pure typed functions. Inputs include immutable instrument identity, source observations, dataset cutoff, fee schedule and policy version. Outputs include values, status, units, periods, methodology version, input evidence refs/digest, assumptions, quality/missingness and typed errors.

```python
def compute_features(snapshot: DatasetSnapshot, request: FeatureRequest) -> FeatureResult: ...
def screen(universe: UniverseSnapshot, request: ResearchRequest) -> CandidateDecisionSet: ...
def rank(features: list[FeatureResult], policy: ScoringPolicy) -> RankedCandidates: ...
def allocate(candidates: RankedCandidates, request: AllocationRequest) -> AllocationResult: ...
def value_portfolio(ledger: LedgerSnapshot, marks: MarkSnapshot) -> PortfolioValuation: ...
```

These are logical interfaces. Match the G0 contract rather than inventing parallel types. No network, model or DB side effects in pure kernels. Use clear units and decimal serialization at financial boundaries. Floating array calculations may be used for statistics where validated tolerance is explicit. Round money/quantity according to dated product rules, not at arbitrary intermediate steps.

### B2. Market and technical analytics

Support raw and adjusted price/NAV series explicitly. Preserve corporate actions and use documented adjustment method for economic returns. Do not double-apply splits, bonuses, dividends or expense. Keep distinct price return versus total return. Missing/suspended sessions remain quality gaps, not zero trades. Compute feature windows using ordered trading sessions, no future rows.

Initial features: return windows (appropriate to instrument and horizon), rolling total return, relative strength versus benchmark, trend/MA (e.g. 20/50/200 sessions), RSI-14, MACD and ATR with declared definitions and minimum history, realized volatility, max drawdown, volume/liquidity, beta/correlation where enough aligned data. Include observation count and missing status. Avoid calculating meaningless indicators for NAV series that lacks intraday high/low/volume.

### B3. Fundamentals and instrument-specific analysis

**Equities:** year-on-year and multi-year revenue/earnings where available, margins, cash flows, total assets/liabilities, debt/equity, ROE/ROCE, EPS, P/E and P/B when applicable, ownership and peer comparison. Preserve consolidated/standalone basis, fiscal periods, source dates and units. P/E for nonpositive earnings is unavailable or not meaningful. Banks and lenders need net interest margin, GNPA/NNPA and capital adequacy when available, rather than inappropriate generic industrial comparisons. Do not compute valuation from missing inputs.

**ETFs:** exchange price and underlying NAV, premium/discount where synchronized, liquidity/spread, expense, tracking difference/error, benchmark, underlying exposure. Treat whole-unit execution and market pricing separately from open-ended MF.

**Mutual funds:** plan/option identity, historical NAV, category/TRI benchmark, rolling returns, drawdown, volatility, AUM and disclosures where supported, expense ratio (avoid double-subtracting TER already included in returns), scheme minimum purchase, lock-in, exit load, redemption/settlement. Fractional units/rupee subscriptions where permitted. Future applicable NAV and exact units are provisional until actual allotment.

**Commodity exposure:** ETF/FoF tradable vehicle, underlying reference series, currency sensitivity, domestic pricing factors and tracking/costs. A gold spot quote is contextual and does not itself create an executable position. Handle data coverage and benchmark date mismatch.

Valuation scenarios may include DCF or peer multiple only when suitable. DCF must explicitly record FCFF/FCFE convention, time periods, discount rate, terminal growth, cash/debt and share count. Reject invalid WACC/terminal denominator and unsupported sector or assumptions. DCF alone is not a one-month return forecast.

### B4. Progressive screening and ranking

Screen every accessible frozen universe instrument according to true hard requirements: asset scope, eligibility/tradability, current usable mark, actual minimum purchase and costs, lock-in horizon where mandatory, user exclusions. Separate missing/unknown constraints from confirmed rejection. A stock's long-term character or sector outlook is a soft factor unless user explicitly excludes a sector. Tie every disposition to rule version and evidence.

After computing features, normalize peer-appropriate cross-sectional factors robustly, specify directions, coverage and weights by horizon and category. Prefer simple understandable policy version with fixed deterministic tie-break (stable instrument ID). Penalize or report insufficient data under a declared coverage rule. Include no-edge/no-eligible and cash outcome semantics. Verified thesis/event evidence may adjust a scoring factor only through a registered, versioned rule. LLM prose does not set hidden scores.

Return individual components, ranks, candidate counts, exclusions, defer reasons and near misses. Preserve previous stage dispositions. Use no invented universal rank formula or preferred stock list. Provide proposed baseline weights/configuration and tests; benchmark and revise only on documented evaluation.

### B5. Portfolio feasibility, scenario and tracking

For capital B, integer/Decimal allowed quantities q and conservative dated buy price p, costs by vehicle, require total purchase exposure plus estimated fees <= B and cash remainder nonnegative. Apply whole equity/ETF units, valid lot size, fund minimum/term and provisional future NAV semantics. Consider all feasible single names and bounded baskets under user concentration, max holding and risk rules. Record search status, objective, assumptions and comparisons. Only call an allocation globally optimal under the formal objective if solver proves it; otherwise describe best evaluated feasible allocation. Include cash alternative.

Charge model explicitly versions actual or estimated transaction costs, brokerage, fees/taxes when supported, stamp/STT/DP/exit-load/spread/slippage as applicable. Do not hardcode claimed current rates without official data; use synthetic fixture schedule initially. Report trading costs separately from optional personalized income-tax assumptions.

Risk estimates include relevant volatility, drawdown, historical distributions and aligned covariance/shrinkage or scenario bootstrap where enough data. Scenarios are assumption-based when actual predictive calibration is unavailable. Report INR downside and net outcomes. Risk metric is not a promise that future losses will be bounded.

Portfolio kernel accepts actual append-only ledger records (buy/sell/distribution/fee/reversal/action). Support partial sales and explicit lot method, fractional fund units, realized/unrealized P&L, cost basis, current market value, cash and mark quality. Apply recorded corporate actions once. Use dated quote/NAV, label stale; missing actual cost/status stays explicit. Never silently infer an actual fill from the original report.

### B6. Evaluation and forecasting qualification

Build an offline evaluation layer separate from report orchestration. Use publication-aware snapshots, historical membership and adjusted returns, next executable price and fee assumptions. Preserve run/model/config/feature versions. Use grouped-by-date walk-forward splits, purge/embargo overlapping return labels, tune on validation only, and preserve untouched test. Compare against cash, broad benchmark, simple momentum and equal weight under common constraints.

Metrics: data coverage, number of independent periods and observations, rank IC, top-k returns, net excess, hit rate, turnover/cost, drawdown/volatility; proper scoring and calibration for probabilities and quantiles where supported. Do not enable a probability of profit unless out-of-sample calibration and sufficient population/method/date metadata exist. Modern language-model training may leak future historical information; separate numeric replay from prospective LLM report evaluation. Track prospective frozen reports without rewriting outcomes.

Optional models such as LightGBM, XGBoost and Qlib may be explored only after baseline data/finance tests and an explicit experimental task. Do not require training, cloud inference or paid compute in first lane completion.

### B7. Upstream reuse

Review [upstream reuse register](../05-upstream-code-reuse.md). FinRobot DCF/math operator and Qlib evaluation utilities are candidate references; inspect exact pinned license/source, retain notices, adapt local pure functions and tests. Qlib region-specific exchange implementation is reference-only due to different market assumptions; do not copy future-informed methods. Avoid speculative formula or code reuse. Test calculations against independently hand-derived cases. Record provenance for copied/adapted code.

## Part C. Implementation milestones and acceptance

| Step | Output |
|---|---|
| Q0 | G0 contract inventory and mathematical fixture plan |
| Q1 | Units, dates, returns, corporate actions and technical analytics |
| Q2 | Asset-specific fundamentals, NAV/ETF/commodity and peer context |
| Q3 | Hard filters, feature screening, transparent ranking and dispositions |
| Q4 | Cost schedule, allocation solver/search, scenarios and portfolio valuation |
| Q5 | Point-in-time replay, baseline metrics, forecast qualification interface |
| Q6 | Acceptance suite, method documentation and lane handoff |

- QUANT-01: hand-computed return and corporate-action cases, no double adjustment, negative P/E undefined.
- QUANT-02: wrong/different statement scopes or units, irregular horizons and publication dates handled; no look-ahead.
- QUANT-03: insufficient history/volume or missing feature stays explicit; deterministic indicator/peer windows.
- QUANT-04: shared INR 5,000 fixture A/D eligible, B unaffordable, C inactive, E stale; complete counts and reason codes.
- QUANT-05: fund fractional minimum plus exit load/lock-in, ETF whole units, commodity benchmark separate, near minimum/rounding edge.
- QUANT-06: ranking stable under input order and ties, source/version, peer normalization, missingness and policy version.
- QUANT-07: allocation total never exceeds capital, correct INR 180 residual in example, compare feasible singles/baskets/cash, reject invalid constraints.
- QUANT-08: actual ledger fixture market value INR 3,700 and P&L INR 70, partial sale, fees, corporate actions, stale/unknown marks and fund units.
- QUANT-09: pure financial functions work without data API, model, network or storage; output schemas conform to G0.
- QUANT-10: temporal split, purge/embargo, historical delist and revision tests; benchmark/cost comparison; uncalibrated probability suppressed.

## Part D. Skills and model/harness setup

OMO Native is separate from OMP and may route work to several providers. Verify actual model name and allowed fallback, quota, instructions and current skill availability in the installed harness. Do not run global setup or credential migration. If invoking persistent execution features, restrict them to this worktree and acceptance criteria and prohibit extra paid model routing. Required: terminal/Git, Python numerical libraries from G0, pytest and docs. Recommended discovered skills: data scientist, programming, debugging, review, financial math test design and verification; use actual local identifiers. Optional primary-source docs/MCP; no broker or hosted finance data access.

Deliver method specifications by version, hand-calculated golden cases, test commands/results, source provenance, known mathematical assumptions/missing coverage and final local commit in handoffs/quant/. Codex independently reviews economic calculations and integration.
