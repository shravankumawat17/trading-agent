# Lane Handoff — CORE (`lane/core`, C1–C4)

- **Baseline Tag / SHA:** `g0-contract-v1` (`9e43a201b05dc63a892c67678582addb84ea55d3`)
- **Applied Contract Version:** `1.0.0` (Alembic head `0002_core_c1_c4`)
- **Branch / Worktree:** `lane/core` (`C:/Users/shrav/.codex/worktrees/stock-g0-core/stock-predictor`)
- **Implemented By:** Gemini Helium in Antigravity (owner-approved takeover from Codex)

## Modules Delivered

- **C1 — Durable PostgreSQL Execution**
  - `backend/src/research_app/db/schema_v2.py` + `backend/migrations/versions/0002_core_c1_c4.py` (`budget_reservations`, `evidence_records`, `tool_calls`, `report_versions`, `claims`, `portfolios`, `portfolio_entries`, `price_marks`)
  - `backend/src/research_app/engine/state_machine.py` (authoritative 13-state FSM & 10-stage ordering)
  - `backend/src/research_app/engine/queue.py` (`DurableQueue`: strict run-then-task lock order, `FOR UPDATE SKIP LOCKED` claims, cryptographic fencing tokens, lease expiry & reclaim, cycle rejection, atomic budget reservation, zero-paid-INR guardrail, pause/resume/cancel with optimistic version checks, monotonic `run_events`)
  - `backend/src/research_app/entitlements/policy.py` (destination egress gate)
- **C2 — Autonomous Reasoning Harness**
  - `backend/src/research_app/tools/registry.py` (typed permission-controlled tool registry; blocks `shell`/`sql`/`place_order`, scope mismatch, unauthorized egress, and prompt injection)
  - `backend/src/research_app/models/gateway.py` (provider-neutral gateway, `FakeModelGateway`, paid provider rejection)
  - `backend/src/research_app/engine/supervisor.py` (max depth `1`, privilege-escalation & recursive `delegate` blocking, order-invariant deterministic fan-in with conflict detection)
- **C3 — Evidence Verification & Immutable Reports**
  - `backend/src/research_app/evidence/verifier.py` (post-cutoff evidence, wrong issuer, stale mandatory quote, fabricated/unattributed claim, and allocation balance checks)
  - `backend/src/research_app/reports/publisher.py` (atomic verify-gated publication, idempotent version replay)
- **C4 — Persistent Portfolio Ledger & End-to-End Runner**
  - `backend/src/research_app/portfolio/repository.py` (owner-scoped append-only ledger, idempotency conflict detection, golden `EQ-A` summary)
  - `backend/src/research_app/engine/runner.py` (`execute_synthetic_run` wiring C1–C3 end-to-end on real PostgreSQL)
- **CR-WEB-01 Resolution:** Added `.gitattributes` enforcing LF line endings for deterministic contract/fixture hashes on Windows.

## Acceptance Status

| Test ID | Requirement | Status | Evidence |
|---|---|---|---|
| CORE-G01 | Blank DB migrations, contract consistency, fixture smoke | PASS | `TEST-RESULTS.md` (`19 passed`) |
| CORE-01 | Concurrent worker race, expiry/reclaim, stale lease fence rejected | PASS | `test_core_01_02_concurrent_claims_reclaim_and_stale_fence` |
| CORE-02 | Crash simulation & restart recovery | PASS | `test_core_01_02_concurrent_claims_reclaim_and_stale_fence` |
| CORE-03 | Concurrent budget reservation, zero paid INR, pause/cancel fencing | PASS | `test_core_03_budget_pause_and_cancel_fencing` |
| CORE-04 | Cycle rejection, cross-run rejection, scope & order-invariant fan-in | PASS | `test_core_04_cycle_rejection` & `test_core_04_delegation_scope_and_order_invariant_fan_in` |
| CORE-05 | Forbidden tools, unauthorized egress, prompt injection, paid model blocked | PASS | `test_core_05_tool_security_entitlements_and_model_policy` |
| CORE-06 | Post-cutoff, wrong issuer, fabricated evidence & infeasible allocation rejected | PASS | `test_core_06_verifier_rejects_bad_evidence_and_infeasible_allocation` |
| CORE-07 | Valid `NO_ELIGIBLE` report, verify-gated & idempotent publication | PASS | `test_core_07_no_eligible_and_idempotent_publication` |
| CORE-08 | Owner isolation & portfolio idempotency conflict | PASS | `test_core_08_09_end_to_end_fixture_and_portfolio_ledger` |
| CORE-09 | End-to-end INR 5,000 fixture run & golden portfolio `3700/3630/70` | PASS | `test_core_08_09_end_to_end_fixture_and_portfolio_ledger` |

## Remaining External Dependencies (Not Duplicated)

- **DATA (`lane/data`):** Live authorized provider adapters, normalized filings/fundamentals/NAV ingestion, and source policy metadata.
- **QUANT (`lane/quant`):** General screening, ranking, scenarios, allocation solver, and general portfolio P&L kernels beyond the G0 `EQ-A` golden case.
- **Cross-Lane Integration (`G2/G3`):** Deferred until owner authorizes integration after DATA and QUANT finish.
