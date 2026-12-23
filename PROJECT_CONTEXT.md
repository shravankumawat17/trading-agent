# Indian Investment Research Agent — shared project context

Version 1.0 | 22 December 2026 | Four-agent handoff

All four development agents must read this document before work. It is the portable project overview and coordination contract. Each agent must also read its own combined PRD/TRD and launch prompt, the applicable original specifications and the frozen contract manifest produced by Codex. This handoff updates the earlier build playbook's sequencing and work ownership for four-agent development; retain the original product requirements and technical invariants. Use the G0 manifest for exact implementation interfaces.

## 1. Product and scope

Build a private, local-first web application for an individual Indian investor. The owner enters investment capital in INR, holding horizon, desired asset category, objective, risk preference, sector or instrument restrictions and free-text research instructions. A persistent autonomous research engine screens the permitted investment universe, investigates credible alternatives, compares candidate evidence, verifies its own research and returns a ranked set of feasible opportunities. It can evaluate an allocation and recommend an alternative when requested. A result may also favor waiting or holding cash when evidence does not support an investment.

The app is chat-oriented. It supports multiple saved research sessions and separate instrument workspaces. The owner can inspect activity while research continues, open an asset dashboard, compare near misses, ask follow-up questions and request a scoped subagent investigation. The owner executes trades outside the app and records actual transactions here. A private dashboard monitors dated price/NAV marks, realized and unrealized P&L, investment exposure and changes to the original thesis.

Supported release categories:

- Indian cash equities, including sector and company-specific queries.
- Exchange-traded funds (ETFs) and open-ended Indian mutual funds. Distinguish scheme, plan and option.
- Commodity exposure through eligible commodity ETFs and funds of funds, including gold and silver where available. Commodity benchmark/spot series are research inputs; the fund or ETF is the investable vehicle.

Binding constraints: single owner, private research indefinitely, web only, target zero additional paid data/inference subscriptions, local operation, read-only research tools, manual external transaction recording. No orders, brokerage execution access, derivatives, leveraged contracts or physical commodity delivery. Existing data rights and application privacy rules govern acquisition, retention, model processing and exports.

## 2. User research example

User enters INR 5,000, one month, Indian equities, moderate risk, no sector restriction. The engine freezes inputs and as-of evidence, resolves the universe, checks category/tradability, affordability (including fees, unit size and other constraints), coverage and freshness, then computes horizon-specific signals.

Every instrument receives an explicit disposition. Hard exclusion follows actual eligibility and user constraints; soft scoring ranks relevant trend, event, fundamentals and risk evidence. Shortlist a practical subset for detailed investigation. An unfashionable sector is not automatically excluded; the agent investigates catalysts and evidence. A long-term quality stock may qualify for a one-month holding period if there is relevant short-term evidence.

The engine delegates scoped tasks for evidence, market/sector analysis, financial fundamentals, peer comparison and critical review. It independently verifies the factual claims, calculation lineage and feasible allocation before publication. Each shortlisted instrument has an inspectable research record. An explicitly requested name can receive a diagnostic even if its tradable allocation is infeasible.

The owner opens a candidate workspace, sees historical performance, chart series, financial metrics, peers, events, scenarios, risks and why alternatives rank lower, then asks more questions. If the owner buys through an external broker, enters actual units, execution price, fees and date; the portfolio ledger tracks reality separately from the original research.

## 3. Architecture and principal interfaces

```mermaid
flowchart TD
    W[Antigravity: Next.js web workspace] --> B[Codex: FastAPI routes and SSE]
    B --> E[Codex: durable orchestration, supervisor, evidence and verifier]
    E --> D[DeepSeek: authorized instrument, filing and pricing data adapters]
    E --> Q[Nemotron: financial calculations, screening, ranking, allocation]
    D --> S[Versioned observations and source artifacts]
    Q --> C[Versioned calculated results]
    S --> E
    C --> E
    E --> M[Local validated model adapter and scoped subagents]
    E --> P[PostgreSQL: run, task, event, report and transaction state]
    E --> B
```

Use one monorepo, Python backend (FastAPI, Pydantic, SQLAlchemy/Alembic, PostgreSQL) and Next.js TypeScript frontend. Worker and scheduler are separate processes from HTTP API and share the typed backend package. Keep large source documents as local content-addressed artifacts. Start with PostgreSQL and simple tested storage; introduce Parquet/DuckDB for measured bulk history needs. API version is /api/v1. REST handles commands and snapshots; SSE replays progress independently of browser connection lifetime.

The model gateway is interchangeable. Local inference or scripted fake models are the default engineering path. Model outputs request only named tools and typed investigations. The backend controls permissions, data rights, budget, stage changes, calculations and completion. An LLM cannot grant itself access, execute trades, arbitrary shell/SQL, publish unchecked facts or declare completion unilaterally.

The authoritative runtime is the PostgreSQL-backed research DAG described in the original TRD, with leased task claims, fencing tokens, persistent attempts, idempotent artifact writes, ordered events, retries/backoff, cancellation, pause/resume and independent verification. Do not add an independent workflow-state authority, microservices, Redis or Kafka without a reviewed design change.

## 4. Division of labor

| Agent | Owns | Main output |
|---|---|---|
| GPT-6.2 Sol / Codex | Shared contracts, infrastructure, API, persistence, runtime, model/tool gateway, supervisor/subagents, evidence and report verification, portfolio ledger persistence and integration | Tested durable research workflow and authoritative API |
| DeepSeek 4.1 Flash / OpenCode | Instrument master, provider adapters, retrieval and normalization, provenance, source acquisition policy inputs, data ingestion/recovery and data coverage | Validated source snapshots and observations consumed by Codex and Nemotron |
| NVIDIA Nemotron / OMO Native | Financial calculations, point-in-time screening, ranking, valuation, scenarios, allocation, portfolio calculations and evaluation | Deterministic typed financial outputs consumed by Codex |
| Gemini Helium / Antigravity | Browser frontend, guided intake, session navigation, progress/subagents, reports, market charts, portfolio and settings | UI using generated API client and verified fixtures |

Codex is the integration authority. The other agents may propose changes to shared schemas, dependency versions, API fields, DB migrations or infrastructure, using a written request with evidence, consumer impact and migration/test plan. They do not independently alter those shared contracts. Each agent uses its own worktree, branch, environment and test database or port. No agent resets, merges or rewrites another agent's branch.

## 5. Baseline sequencing and interface freeze

**G0 — contract foundation:** Only Codex starts. It establishes the repository, architecture, migrations, baseline toolchain, test runners, canonical domain contracts, OpenAPI snapshot and generated TypeScript client. Include deterministic synthetic fixtures, stub providers and stub quant implementations, fixture model, sample REST responses/events, integration-test harness and an ownership map. Freeze a reviewed commit and create a baseline manifest with commit SHA, schema/contract versions, generated-client digest, commands and test results. The baseline's contract names may differ from illustrative names in the planning documents; freeze the actual names once and update the manifest.

**G1 — isolated construction:** Four separate local Git branches/worktrees start from that same commit. Start Codex engine work, OpenCode data work, OMO quant work and Antigravity frontend work together. The parallel agents use fakes and immutable examples to avoid waiting on live implementations. They maintain their own handoff directory and do not mutate another agent's work. Data and quant are independently tested using canonical fixtures.

**G2 — integration:** Stop or finish feature edits. Codex reviews diffs and test evidence, integrates the data branch, then finance branch, then engine branch as dependency-compatible with the baseline, then web branch. The precise order can change if reviewed dependencies require it; integration authority remains Codex. Resolve conflicts explicitly and rerun all consumer contracts after any shared change.

**G3 — product verification:** Run a complete offline research scenario, crash/restart recovery, data-rights tests, all asset types, actual transaction-recording and dashboard P&L, browser reconnect, and report/evidence checks. Then qualify authorized live data and exact local model. A working mock-only demo is a milestone, not completion of the live-provider milestone.

## 6. Required common contracts

The foundation must define precise types and a generated schema/fixture for each boundary. Examples below state required semantics, not a pre-existing implementation.

| Boundary | Required domain data |
|---|---|
| ResearchRequest | Session, immutable revision, capital Decimal string INR, horizon and calendar semantics, universe/category, objective, risk preferences, constraints, additional instructions, as_of and execution budget |
| InstrumentIdentity | Stable ID, ISIN where applicable, asset type, exchange/segment, ticker history, fund scheme/plan/option, effective dates, unit/lot semantics, currency |
| SourceObservation | Data kind, instrument, period, publication time, observation time, retrieval/revision time, units/scale, provenance/evidence locator, quality flags and rights metadata |
| ProviderResult | Typed payload or artifact reference, capability, status, error category, retryability, source/entitlement/version, freshness and missing fields |
| DatasetSnapshot | Immutable identity and cutoff, licensed input references, hashes, revisions, quality and coverage manifest |
| FeatureResult | Instrument and snapshot, method/version, numeric values or typed unavailable states, units, comparable period, input refs, assumptions and quality |
| CandidateDecision | Hard/soft stage disposition, reproducible reason/rule, score components, evidence refs, coverage and rank |
| QuantResult | Metric/forecast/scenario kind, deterministic calculation lineage; forecast validation and calibration metadata when supported |
| AllocationResult | Whole shares/ETF units, scheme minimum/fractional NAV semantics, per-position cost, residual cash, feasible alternatives and constraints |
| ModelToolRequest/Result | Validated structured arguments, run/task/candidate/as-of, allowed tool, source rights, budget, evidence refs, error and usage |
| WorkerResult | Scope, role, obligations, claims/evidence/calculations, conflicts, missing fields, usage, follow-up proposals and status |
| ResearchReport | Versioned verified result, objective, coverage, candidates, ranking, alternatives, scenarios, citations and explicit gaps |
| PortfolioEntry/Mark/Valuation | Recorded actual fills and corrections, units/date/cost, dated mark, ledger method, realized/unrealized calculations and freshness |
| RunEvent | Ordered per-run seq, event type, timestamp, safe typed payload and current gate/coverage metadata |

Data adapters output facts and typed unavailable/error statuses. Quant functions accept snapshots and perform calculations without external network access or LLM. Engine calls these modules using validated application services. UI fetches typed resources only. Source data and generated model text are not interchangeable.

### Shared API surface

Baseline must publish endpoints for sessions, run creation/status/events, pause/resume/cancel, candidate lists, report revisions, follow-up messages/research, asset series, evidence access, portfolios and entries, marks, summary and timeline. Distinguish write commands from progress reads. Every mutation has idempotency semantics. Use a consistent owner context derived from authentication, a typed error envelope, serializable decimal strings and explicit timestamps. The original TRD contains the detailed endpoint intent.

### Shared fixture

Synthetic request INR 5,000, 30 calendar days (resolved exchange sessions), equities. Five instruments: A INR 900 active, B INR 6,000 active, C INR 400 inactive, D INR 1,200 active, E INR 500 stale. Synthetic buy fee INR 10 per selected instrument. A and D are eligible, B unaffordable, C inactive, E has a freshness gap. Example feasible combination A x4 and D x1 costs INR 4,820, leaving INR 180. No fabricated score or profit claim follows automatically. Enter actual A x4 at INR 905 plus INR 10 costs, mark INR 925, market value INR 3,700 and unrealized P&L INR 70 before exit costs. Each agent consumes the same versioned fixture.

## 7. Financial methodology

- Use date-aware, point-in-time observations. Fiscal period is distinct from publication time; post-cutoff data cannot inform historical replay. Preserve revisions, adjustment methods and source timestamps.
- Money uses Decimal or integer paise at economic boundaries. Quant calculations include source units, formulas, method IDs and input hashes. Missing values remain explicit.
- Use horizon- and category-specific methods. Short-horizon focus includes tradability, volatility, momentum and relevant catalysts; longer horizons increase business quality and valuation relevance.
- Compare appropriate peers and benchmark. For banks, use applicable banking metrics; for ETFs, market price versus NAV, liquidity, cost and tracking; for funds, NAV, scheme terms, exit load, mandate, concentration and benchmark; for commodities, underlying price, currency and vehicle characteristics.
- Initial ranking is transparent and deterministic. If future-return models are added, separate forecast validation from research/report completeness; compare out-of-time and prospective performance with cash and simple benchmarks. Never derive a probability from text confidence or treat future profit as assured.
- Allocations evaluate feasible singles and baskets and residual cash using actual minimums, lot sizes, fees and risk preferences. Mutual fund future applicable NAV is uncertain until allotment.

## 8. Evidence, data rights and security

Upstox's documented private read-only API and private ML/storage terms are preferred where the owner has eligible access. Use current provider documentation; do not invent endpoints, scrape NSE undocumented paths or automatically ingest website data without permitted usage. AMFI NAV/filings/macro sources use sanctioned access or user-import when permitted. Every source declares capability, acquisition method, use/storage rights, destination rights, terms revision, freshness and coverage.

Protected market data, portfolio data and API credentials stay out of remote coding-agent contexts, hosted LLMs, telemetry and logs unless explicitly permitted. Engineering tests use synthetic fixtures. Real secrets belong in the local ignored environment, never tracked. Optional external research connectors must be verified and disabled if entitlement is unknown. Product runtime never grants arbitrary shell, filesystem, write-account, trading or unrestricted web capabilities to a model.

Treat fetched documents and tool results as untrusted data. Validate arguments, URLs, identifiers, publication timestamp, role scope, limits and evidence ownership. Tool errors are typed; transient errors retry within limits; entitlement/auth issues block acquisition visibly. Result status distinguishes completed research with no eligible opportunity from incomplete data-limited research.

## 9. Coding agent working rules

1. Read this file, assigned PRD/TRD, contract manifest, relevant original TRD sections, and repository instructions. Inspect working tree, branch and tests first.
2. Make a scoped task checklist. Work through it using observable outputs. Record progress in the assigned handoff file after meaningful milestones.
3. Use actual local files, provider documentation, repository source and executable tests as evidence. If a capability is unknown, mark it uncertain and verify. Do not invent methods, APIs, package versions or test output.
4. Use baseline fixture contracts and fakes. Add focused regression tests for new behavior. If tests fail, diagnose the cause and fix within scope. Never delete or weaken required checks to make them pass.
5. Review changes, run exact verification commands, record results and remaining limitations. If blocked by an external dependency or a shared contract issue, finish independent work, file a concrete handoff and stop only when no approved action can progress the task. Preserve checkpoints for another session.
6. Work in the assigned worktree only. Do not use destructive Git operations, modify shared/global harness configuration, edit other-agent paths, commit secrets, push, deploy, or spend money. Local commits on the assigned branch are authorized only as part of the coding launch prompt.
7. Copy upstream code only at a pinned revision with compatible license, attribution, minimal scope, local adaptation and regression tests (see reuse register).

The application is persistent by design. Coding harnesses also need checkpointed tasks and reproducible evidence. A model timeout, quota limit, missing external data or irrecoverable error must result in a clear blocked/resumable state with completed artifacts, rather than an invented success or wasteful loop.

## 10. Completion evidence

Each agent produces handoffs/<agent>/STATUS.md, TEST-RESULTS.md, CONTRACT-REQUESTS.md (if needed), and THIRD-PARTY.md (if applicable), plus a final local Git commit hash. Include baseline SHA, code paths, completed/missing criteria, commands with exit status, known limitations, exact contract versions and any suggested follow-up. Test outputs may be summarized and referenced to local logs rather than exposing sensitive provider records.

Final release requires a fixture-backed integrated run from request to report, validated allocations, recoverable worker restart, subagent fan-in, frozen report versions, browser progress replay, all three categories, portfolio ledger cases, and explicit data entitlement and local model qualification. Profit prediction is evaluated and published only within documented model scope and validation. Private live use requires an authorized token and actual market data checks; fixture testing alone does not certify provider coverage.

## 11. Source and reference documents

Original requirements and research:

- [Complete PRD](../01-product-requirements.md)
- [Complete TRD](../02-technical-requirements.md)
- [Original work-package playbook](../03-codex-build-playbook.md)
- [Research evidence dossier](../04-research-evidence.md)
- [Upstream source reuse register](../05-upstream-code-reuse.md)
- [Coordinator implementation plan](../06-four-agent-implementation-plan.md)

Handoffs:

- [Codex — foundation and engine](CODEX-PRD-TRD.md), [launch prompt](CODEX-PROMPT.md)
- [DeepSeek — financial data](DEEPSEEK-PRD-TRD.md), [launch prompt](DEEPSEEK-PROMPT.md)
- [Nemotron — quantitative research](NEMOTRON-PRD-TRD.md), [launch prompt](NEMOTRON-PROMPT.md)
- [Gemini Helium — web application](GEMINI-PRD-TRD.md), [launch prompt](GEMINI-PROMPT.md)
- [Harness and agent setup guide](HARNESS-SETUP.md)
- [Integration and release guide](INTEGRATION.md)

When copied into the repository, keep this document and all handoff files in docs/specifications/agent-handoff/, and the source requirement Markdown files in docs/specifications/ so these relative links remain valid. The repository's accepted contract manifest supersedes examples in these planning documents for precise code names.
