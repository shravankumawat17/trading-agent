# Engine-first implementation playbook
## Indian Investment Research Agent

**Version:** 1.0 | **Decision date:** 22 December 2026

Read 01-product-requirements.md for intended behavior, 02-technical-requirements.md for normative contracts, and 04-research-evidence.md for underlying design evidence. Build a private web application only. Zero paid data/inference is the initial default. This is a development plan, not an already implemented repository.

## 1. Implementation operating model

The owner will use Codex to implement the engine across successive work packages. Codex owns financial and workflow correctness. Additional coding models may implement UI components, chart presentation, fixture generators, carefully bounded source adapters and test utilities once contracts are approved. Keep every task small enough to independently validate.

Do not issue a single instruction to build the entire application in one pass. Begin each work package on a clean baseline, review applicable requirements, develop the minimum complete vertical slice, run checks, and update the traceability matrix. A work package remains open if its criteria fail. Use recorded, reproducible evidence to decide whether to progress; no checkpoint requires paying a vendor. Never let a code agent invent financial data, API endpoints or returns.

## 2. Decisions frozen before coding

| Topic | Decision |
|---|---|
| Repository | One monorepo, Python backend and Next.js web frontend |
| Environment | Local Windows browser; containerized or locally installed PostgreSQL and independently running API/worker |
| Runtime | Python typed stages; PostgreSQL durable task DAG, leases and append-only event stream |
| Inference | Model-neutral adapter; local Ollama or llama.cpp first, one inference lane |
| Source access | Official documented API or explicitly permitted import; no unauthorized automated data acquisition |
| Assets | Ordinary NSE equities, ETFs, open-ended mutual funds, commodity exposure via ETF/fund |
| Portfolio | Manual external transaction records and versioned marks; read-only research tools |
| Financial approach | Deterministic calculations and reproducible scoring; optional separately validated statistical predictors |
| Data rights | Private-owner workspace and local handling; no automatic paid or remote fallback |
| UI | Original, chat-driven browser experience; adapt stable APIs after engine proves functionality |

### Local hardware qualification

The current machine has an Intel Core 5 120U, roughly 16 GB RAM and integrated Intel graphics, with Ollama available. Large Nemotron artifacts in the 18-25 GB range do not fit comfortably with OS, database and context overhead. Use low-memory installed model tags for schema/extraction smoke tests and an offline scripted model for engineering. Consider a genuinely free hosted provider only if its quota and processing rights permit the exact inputs; zero subscriptions do not imply unlimited compute.

## 3. Work package sequence

Estimates are focused engineering days for one beginner assisted by coding agents, excluding unexpected data-source or hardware blockers. The full product is a multi-week project. The first objective is a runnable backend vertical slice; then broaden capabilities.

### WP00. Project skeleton (1-2 days, Codex)

Create repository, docs, Python package, test runner, lockfiles, migrations, local environment template, health command and Compose or equivalent setup. Start database, API, worker and web placeholder. Record decisions in ADRs. Use synthetic inputs only.

Acceptance:
- [ ] All processes boot locally, and DB migrations apply to an empty database.
- [ ] API health includes database status, worker heartbeat and provider configuration presence, without secrets.
- [ ] Unit/lint/typecheck commands run offline in CI; no paid runtime dependencies.
- [ ] Local bindings and owner authentication plan are documented.

### WP01. Data contracts, source entitlements and identity (3-5 days, Codex)

Implement stable instrument identity, historical listing/alias records, currency/units/timezone types, source registry, entitlement and destination checks, raw artifact integrity, normalized observations, dataset manifests and fixture adapters. Treat published-at and observed-at separately. Introduce explicit missing/stale statuses.

Acceptance:
- [ ] Security identity survives symbol change and distinct exchange/provider IDs never collide.
- [ ] Test a wrong-unit statement, future-dated release, stale quote, missing series, duplicate observation and restricted destination.
- [ ] Ingestion idempotency preserves one logical output per source revision.
- [ ] Private local source data cannot reach a disabled hosted inference/export path.

### WP02. Deterministic financial engine and screening (4-6 days, Codex)

Implement equity price history, corporate-action policy, adjusted return series, technical indicators, sector-aware financial metrics, affordability, fees, horizon-aware feature schema, candidate disposition and ranking. Use synthetic inputs with hand-calculated expected outputs and an as-of-aware fixture.

Acceptance:
- [ ] Price and money use Decimal or integer paise at financial boundaries.
- [ ] INR 5,000 test rejects an unaffordable share after fees and resolves stale quote explicitly.
- [ ] All candidate dispositions reconcile to the frozen universe; ranking and tie break reproduce exactly.
- [ ] Split and dividend adjustments are applied once; negative earnings P/E is undefined.
- [ ] Later financial results cannot change an earlier historical evaluation.

### WP03. Persistent research scheduler (5-8 days, Codex)

Implement the authoritative run lifecycle and stage machine with transactional successor scheduling, queue claiming, attempt logging, timeouts, lease fencing, retry/reclaimer, cancellation, pause/resume, immutable snapshots and event sequence. Start with deterministic tasks. Put no model into the critical path yet.

Acceptance:
- [ ] A worker can die before a tool call, after it returns, and after commit. Recovery yields one logical result and preserved progress.
- [ ] Two workers cannot both commit the same task or publish the same report.
- [ ] Concurrent budget reservation cannot exceed configured limits.
- [ ] Pause, cancellation, expired leases, failed dependencies, transient retry and blocking input each have tested state transitions.
- [ ] A browser or CLI disconnect does not affect run execution.

### WP04. Model adapter and first-class subagents (4-7 days, Codex)

Implement local provider adapter, strict schema parsing, typed tool registry, context assembly, scoped supervisor and child delegation, evidence ledger, conflicting-claim registration and deterministic fan-in. Scope tools by domain, candidate, source rights, cutoff and budget. Test with a scripted FakeLLM before using actual model inference.

Acceptance:
- [ ] Supervisor delegates two independent tasks; completion order does not change merged evidence or rank.
- [ ] Child cannot create further children or broaden tool permissions.
- [ ] Unauthorized tool, malformed data, prompt injection and fabricated citation tests are rejected.
- [ ] Global local-model concurrency one, independent I/O tasks may run concurrently.
- [ ] Budget pause yields resumable state; zero paid fallback confirmed.
- [ ] Offline test suite is entirely deterministic; exact installed model receives a separate tool/JSON quality benchmark.

### WP05. Verification, ranking and complete equity run (4-7 days, Codex)

Implement mandatory coverage matrix, deterministic claim verifier, source-locator validation, candidate comparison, whole-share allocation and immutable publication. Support clear partial/no-eligible/no-edge results. Implement CLI, REST creation/query and run events. Use the TRD section 18 fixture.

Acceptance:
- [ ] A full fixture session returns an audited shortlist and feasible allocation, with unresolved coverage visible.
- [ ] Report cannot be published complete until independent verification passes.
- [ ] No unsupported forecast probability; every material fact references resolvable evidence and every calculated metric has reproducible inputs.
- [ ] A contradictory source schedules targeted additional research, limited by configured repair policy.
- [ ] Changing constraints creates a linked run; original artifact remains immutable.

**Critical gate:** run WP00-WP05 end-to-end from a blank database using only offline fixtures; restart the worker mid-run. Only then add UI and live data.

### WP06. Upstox and permitted reference data (3-6 days, Codex for policy/contract, adapter model for mapping)

Obtain the owner's private read-only Analytics Token in an environment variable. Verify current use policy and exact API capabilities. Test one instrument before requesting the pilot universe. Add historical EOD, instrument master, quote, fundamentals, news and company actions as supported. Import permitted documents, fund NAV and macro data through explicit adapters. Preserve error/redaction handling.

Acceptance:
- [ ] Only documented API endpoints and approved acquisition mechanisms are used.
- [ ] Live smoke identifies one stock by stable ID and compares selected price/financial figures against the provider's displayed data or permitted reference.
- [ ] Rate limit, credential rejection, missing history, malformed responses and disconnected live feed all have explicit handling.
- [ ] No secrets in logs, reports, model context or source code.
- [ ] Track coverage per source and instrument before expanding the universe.

### WP07. Funds, ETFs and commodity exposure (4-7 days, Codex domain core)

Extend typed asset policies and schemas. Implement fund scheme identity, NAV, min subscription, lock-in, exit load, fee semantics and category benchmark; implement ETF tradability, volume, tracking and market-price/NAV distinction; implement commodity ETF/FoF exposure using dated underlying factors and currency/vehicle evidence.

Acceptance:
- [ ] High NAV with permitted fractional purchase is handled correctly; ETF whole-unit constraints remain intact.
- [ ] Fund returns and charts use NAV, with publication and prospective execution semantics.
- [ ] Source gaps produce coverage warnings; no fabricated low-latency NAV or unavailable financial size.
- [ ] Commodity spot is not rendered as a purchasable direct instrument; underlying/vehicle distinction is visible.
- [ ] Each asset class completes research with its applicable evidence obligations, and cross-class comparison discloses different risk/return semantics.

### WP08. Chat and workspace UI (4-8 days, delegated coding models)

Generate typed frontend API client from the reviewed backend OpenAPI spec. Build structured intake, session list, event-based progress, subagent work cards, ranked candidate report, asset tabs, evidence viewer and follow-up chat.

Acceptance:
- [ ] Every view uses actual API contracts, including waiting, stale, partial, cancelled and blocked states.
- [ ] Closing the browser and reconnecting replays persisted events.
- [ ] Original result links and point-in-time metrics display accurately, and asset selection opens the same verified artifact.
- [ ] Accessible controls and responsive layouts verified in browser; no frontend-side finance/ranking logic duplication.

### WP09. Personal portfolio ledger (3-5 days, Codex calculation core; delegated client)

Implement immutable entries, correction/reversal, multiple lots, cash/dividends/fees, price/NAV marks and realized/unrealized P&L. Respect actual execution price rather than assumed recommendation. Add watchlist refresh and time-stamped dashboard, then optional thesis follow-up.

Acceptance:
- [ ] TRD fixture portfolio reconciles exactly.
- [ ] Partial sale, duplicated request, fee, dividend and corporate-action handling pass golden tests.
- [ ] Stale marks and unknown costs are labeled.
- [ ] Portfolio queries and all artifacts are owner scoped.

### WP10. Financial and agent evaluation (5-10 days initial; continuous)

Add replay cases, baseline strategy, point-in-time snapshots, costs, temporal splits, candidate universe history, recommendation outcome ledger, report correctness and tool-use tests. Benchmark model-free engine versus model assistance. Only then experiment with LightGBM/XGBoost, optional Qlib and calibrated return forecasts.

Acceptance:
- [ ] Train/tune/test and shadow prospective periods are frozen before evaluating.
- [ ] Benchmark and cash comparisons include execution assumptions and costs.
- [ ] Report ranks, forecast accuracy, factual accuracy and task completion are separate metrics.
- [ ] Unsupported probabilities or forecast claims are disabled; degradation triggers baseline mode.

## 4. The first 10 working days

Aim to deliver a small CLI proof through WP00-WP03 first. The following is a sequencing target, and difficult invariants may take longer.

| Day | Focus | Tangible artifact |
|---|---|---|
| 1 | Repository and local runtime | README, environment template, migration and tests |
| 2 | Domain contracts | Canonical instrument, observation and source policy types |
| 3 | Frozen fixtures | 5 instrument fixture plus financial report and calendar |
| 4 | Data identity and validation | Quality reports and idempotent import |
| 5 | Feature calculations and affordability | Golden numeric tests and candidate decision JSON |
| 6 | Research run and task schema | Migration, state transition tests |
| 7 | Claim/fencing and resource budget | Concurrency and stale-lease tests |
| 8 | Worker retry and recovery | Restart tests, persisted run event history |
| 9 | Deterministic research DAG | End-to-end execution without model |
| 10 | Review and stage handoff | Recorded demo, failed cases, next bounded WP04 task |

Do not wait until day ten to review. Run the relevant deterministic tests every day and carry failed items forward until fixed.

## 5. Instructions for Codex and coding subagents

Copy this prompt into the project conversation for each package:

```text
Read 01-product-requirements.md, 02-technical-requirements.md,
and 03-codex-build-playbook.md. Implement WP00 only.

Inspect the existing repository and applicable instructions. Confirm
the authoritative interfaces and dependencies. Write focused, readable
code; implement the normal entry point and all acceptance criteria.

Use offline fixtures and test-first regression cases. No paid API,
trade execution or unauthorized acquisition. Do not expand scope.
Do not delegate the schema/queue/verifier authority to a UI agent.

Verify the implementation with the exact relevant commands. Produce
a short change summary, test results, assumptions, and unresolved
issues. Preserve the existing work of other agents. Once WP00 passes,
provide the next package's prerequisites, then stop for this milestone.
```

For a delegated UI model, replace WP00 with one named UI work item and its exact generated API types. For an adapter model, provide the authorized provider documentation, test fixture schema, and target files. For agent review, request an independent review of the implementation against the accepted package without editing files until findings have been assessed.

## 6. Traceability checkpoints

| Requirement group | Owner gate | Proof |
|---|---|---|
| Intake, identity, source rights | WP01 | Domain tests and fixture import |
| Screening, affordability, numerical values | WP02 | Golden feature table and decision ledger |
| Persistent execution | WP03 | Worker restart, idempotency, cancellation tests |
| Model and subagents | WP04 | Schema/tool limits, fan-in and adversarial test results |
| Verified results | WP05 | Complete offline reference run and immutable report |
| Data and all categories | WP06-07 | Coverage reports, asset-specific fixture and smoke tests |
| Chat/dashboard UX | WP08 | Browser walkthrough and reconnect |
| Portfolio monitoring | WP09 | Golden ledger and current mark |
| Forecasting integrity | WP10 | Backtest protocol and prospective outcomes |

Gate evidence should be saved in the repo as a short engineering record, including exact command, tested commit, counts and errors. Future coding sessions should start from those records rather than from vague claims of completion.

## 7. Build sequence decision

Begin with WP00 and proceed through WP05 using offline fixtures. This is the shortest path to proving the actual research engine before spending effort on a large visual interface or a large model. Add verified Indian data adapters, the wider asset universe, and the browser experience using the same contracts. Once the engine works, consider model improvements based on observed evaluation failures. The project does not depend upon training a proprietary LLM.

## 8. Reuse upstream source and improve it

At the beginning of WP00, ask a dedicated coding/research subagent to review the candidates in 05-upstream-code-reuse.md. For each relevant work package, have the subagent inspect exact source, license, dependencies and tests at a pinned commit. If the module fits, copy the smallest compatible function or file, preserve original notices, adapt it to our domain contracts and write India-specific regression cases. Examples include FinRobot valuation/numeric grounding (WP02/WP05), TradingAgents role handoffs and OMP goal lifecycle (WP03/WP04), OpenBB fetcher models (WP01/WP06), and Qlib evaluation utilities (WP10).

Require an upstream provenance record, imported file diff and passing targeted tests. Codex reviews and integrates each adaptation. The source repository does not determine our workflow state, source rights, execution permissions, portfolio ledger or report completion. The application has a single authoritative implementation for each domain rule. Use the source register's reference-only entries as design patterns; copy source code only where the pinned license and file-level terms permit it.
