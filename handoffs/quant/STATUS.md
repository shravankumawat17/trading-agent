# Lane Handoff — QUANT (`lane/quant`, Q0–Q6)

- **Baseline Tag / SHA:** `g0-contract-v1` (`9e43a201b05dc63a892c67678582addb84ea55d3`)
- **Applied Contract Version:** `1.0.0` (frozen G0 `research_app.contracts` unchanged)
- **Branch / Worktree:** `lane/quant` (`C:/Users/shrav/.codex/worktrees/stock-g0-quant/stock-predictor`)
- **Completed By:** Gemini Helium in Antigravity (resumed after OMO paused on incomplete `Q1` drafts; removed unused scratch `indicators_no_comments.py`)

## Modules Delivered

- **Q1 — Money, Returns, Corporate Actions & Indicators (`backend/src/research_app/quant/`):**
  - `money.py`: `round_paise`, `round_quantity`, `to_paise`, `from_paise`, `gross_cost`, `format_inr`
  - `markets.py`: `CorporateAction`, `PricePoint`, `AdjustmentResult`, `price_returns`, `total_returns`, `window_return`, `adjust_for_corporate_actions` (prevents double-adjustment)
  - `indicators.py`: `sma`, `ema`, `rsi`, `annualized_volatility`, `max_drawdown`, `relative_strength` (explicit `None` on insufficient history/missing inputs)
- **Q2 — Asset-Specific Metrics (`backend/src/research_app/assets/metrics.py`):**
  - `compute_equity_metrics` (negative/zero EPS or BV yields undefined `None` P/E or P/B)
  - `etf_premium_discount`, `mutual_fund_units_for_amount` (fractional units + minimum check), `commodity_vehicle_spread`
- **Q3 — Hard Filter & Deterministic Ranking (`backend/src/research_app/screening/engine.py`):**
  - `hard_filter` (asset scope, user exclusions, tradability, freshness, point-in-time cutoff, affordability)
  - `rank_candidates` (stable tie-break on `instrument_id`)
- **Q4 — Allocation & Portfolio Ledger Kernel (`backend/src/research_app/portfolio/calculations/ledger.py`):**
  - `allocate_capital` (capital-balance guaranteed; preserves G0 INR 5,000 fixture `EQ-A x4, EQ-D x1, residual INR 180.00`)
  - `value_portfolio_ledger` (FIFO cost basis, partial sales, fees, dividends, reversals, fractional units, point-in-time marks)
- **Q5 — Offline Evaluation & Calibration Gate (`backend/src/research_app/evaluations/metrics.py`):**
  - `purged_walk_forward_split` (purge/embargo buffer), `hit_rate`, `calibrate_probability_gate` (suppresses uncalibrated probabilities when OOS count < 30)

## Acceptance Matrix

| ID | Status | Evidence |
|---|---|---|
| QUANT-01 | PASS | `test_quant_01_money_returns_and_corporate_actions` |
| QUANT-02 | PASS | `test_quant_02_03_indicators_missingness_and_drawdown` |
| QUANT-03 | PASS | `test_quant_02_03_indicators_missingness_and_drawdown` |
| QUANT-04 | PASS | `test_quant_04_05_06_hard_filter_assets_and_stable_ranking` |
| QUANT-05 | PASS | `test_quant_04_05_06_hard_filter_assets_and_stable_ranking` |
| QUANT-06 | PASS | `test_quant_04_05_06_hard_filter_assets_and_stable_ranking` |
| QUANT-07 | PASS | `test_quant_07_08_09_allocation_and_portfolio_ledger` |
| QUANT-08 | PASS | `test_quant_07_08_09_allocation_and_portfolio_ledger` (golden `3700/3630/70` + partial sale realized `80.00`) |
| QUANT-09 | PASS | Pure offline execution with zero network/LLM/DB calls |
| QUANT-10 | PASS | `test_quant_10_purged_walk_forward_and_calibration_gate` |

## Contract Requests
None. All modules import frozen G0 `research_app.contracts` directly with zero new dependencies.
