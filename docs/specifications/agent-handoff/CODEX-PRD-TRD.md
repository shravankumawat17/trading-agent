# Codex — foundation, autonomous research engine and final integration

Assigned harness: Codex Desktop or CLI | Assigned model: GPT-6.2 Sol | Lane: CORE

Read [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md), [complete TRD](../02-technical-requirements.md) sections 1–21 and 26–27, and [original PRD](../01-product-requirements.md). The engine owns product truth and the contract baseline.

## Part A. Product requirements

### A1. Outcome

Deliver a restart-safe local financial research engine that coordinates authorized data and deterministic quantitative services, invokes a bounded reasoning model, delegates scoped subagents, checks evidence and publishes complete or explicitly partial reports. Expose persistent chats, research jobs, results and a manually recorded portfolio through an authoritative API. Lead final integration of the other three lanes.

The owner should be able to submit an INR 5,000, one-month equity request, close the browser, recover the worker from a restart, return to the session and see the same research progress and verified output.

### A2. Functional requirements

| ID | Requirement |
|---|---|
| C-01 | Establish Git repository, reproducible tools, shared contracts, fixture dataset and backend/frontend contract scaffolds before any other lane begins. |
| C-02 | Provide persistent sessions, owner-scoped immutable request revisions, structured investment intake, supervised run lifecycle and event replay. |
| C-03 | Admit runs only with valid typed request, permitted assets, explicit budget, normalized horizon, source rights and scope. Return a stable run ID immediately. |
| C-04 | Execute durable stage DAG; lease and fence workers, handle attempts, dependency order, idempotency, pause/resume, cancellation, transient retries and external blocking. |
| C-05 | Invoke the data and quant modules through approved contracts, with deterministic fakes usable in every test. |
| C-06 | Run scoped supervisor and research subagents using validated model tools, inherited budget, cutoff, roles and source permissions; persist output and conflict evidence. |
| C-07 | Maintain calculation and claim provenance, verify numeric claims, source locators, universe coverage, allocation and report fields independently of the LLM. |
| C-08 | Publish an immutable typed report only when required gates pass; publish explicit partial/gap states where meaningful. Provide no-eligible/no-edge outcomes. |
| C-09 | Provide follow-up analysis tied to source report and evidence with explicit snapshot-refresh semantics. |
| C-10 | Provide authoritative transaction ledger persistence, owner isolation, data marks and portfolio valuation API wired to quant functions. |
| C-11 | Serve generated REST/OpenAPI and ordered SSE contracts used by Gemini; include user-readable progress of subordinate tasks and candidate reduction. |
| C-12 | Verify complete integrated application against shared fixtures, then qualify authorized local data and model in the owner's environment. |

### A3. User stories

- As the owner, I start a research session with constraints and can see progress after reload, pause and resume or cancel without losing completed work.
- As the owner, I can see each child investigator's assignment, status, attributable findings and reasons for missing information.
- As the owner, I see a report explaining what qualified, which facts support its claims, what alternatives were compared and why the result addresses my request.
- As the owner, I record real investments independently of suggestions and obtain consistent ledger and mark-to-market values.

### A4. Out-of-scope ownership

DeepSeek implements provider acquisition/normalization; Nemotron implements financial formulas, screens, ranking, scenarios, allocation, P&L kernels, and evaluation; Gemini implements browser pages. Codex owns their interfaces, data rights enforcement, storage and runtime wiring. Do not duplicate provider or quantitative algorithms while awaiting their branches. Use fixtures or fakes in your worktree.

## Part B. Technical requirements

### B1. Stage G0 — establish the foundation (only Codex starts)

1. Locate the user-selected implementation repository path and inspect its state. If new, initialize one repository only when the user launches implementation. Copy common handoff and original Markdown specs into docs/specifications/ with relative links intact. Set root AGENTS.md to read project context, contract manifest and owned lane spec.
2. Create Python backend and Next.js frontend skeleton using verified locally installable versions. Establish Python lock/requirements and Node lockfile, reproducible test commands, formatting/typechecking, local environment template, migrations, PostgreSQL, test DB isolation, local-only bindings and optional Docker Compose. No secrets in repository.
3. Freeze shared Pydantic contracts, enum meanings, error envelope, decimal/time conventions, protocol interfaces and schema test fixtures. Ensure type validation and restricted source handling. Generate OpenAPI and TypeScript client from one canonical API schema, including browser mock responses and SSE examples. Do not create an API that only works in a design document.
4. Provide usable fakes for data providers, quant service, model, clock and artifacts. A fixture application path must demonstrate API admission/status and a simple deterministic data-to-quant result. All agents can run their lane against this baseline. No live token or paid model is necessary.
5. Define exclusive path map and branch names; record actual repo paths, versions, dependency commands, fixture data, OpenAPI digest and baseline SHA in docs/contract-baseline.md. Publish a baseline local commit. Create or authorize separate local worktrees for the 4 lanes from that commit; follow the host worktree conventions and do not overwrite any existing checkout.
6. Verify all skeleton builds and tests, contracts and generated-client consistency. Stop after G0 for the owner to launch the other three prompts on their assigned worktrees. Engine development follows separately on the CORE branch.

Foundation must contain specific domain interfaces and fixtures for instrument master, SourceObservation/ProviderResult, immutable dataset snapshots, FeatureResult/CandidateDecision, quantitative/golden results, allocation, model tool and subagent jobs, report, ledger, event and error schemas. Publish source modules/import paths in the manifest, not only prose names.

### B2. Owned files after G0

- Root AGENTS.md, README, shared configuration/lockfiles, infra/, contracts (shared Pydantic or schema module), OpenAPI/generated client, baseline fixtures, shared integration tests and DB migrations.
- backend/src/research_app/api/, core/, db/, entitlements/, engine/, models/, tools/, evidence/, reports/, and portfolio ledger/persistence paths as frozen in G0.
- handoffs/core/ and integration artifacts.

Never change independent implementations in another active worktree. Review proposed interface/dependency changes centrally, generate a new version, communicate it to consumers and retest. During integration, merged code may require scoped fixes as recorded.

### B3. Durable engine

Authoritative stages ADMIT → PLAN → SNAPSHOT → HARD_FILTER → FEATURE_SCREEN → DEEP_RESEARCH → COMPARE → ALLOCATE → VERIFY → PUBLISH. Branches and dependencies are explicit. Model-proposed tasks are validated against allowed domain roles, obligations, candidate sets, resources and the stage. The engine can return to targeted repair after verification.

Lifecycle statuses (canonicalize exactly in G0) QUEUED, RUNNING, WAITING_RETRY, WAITING_INPUT, BLOCKED_DATA, PAUSING, PAUSED, BUDGET_PAUSED, CANCELLING, CANCELLED, FAILED, PARTIAL, COMPLETE. Status and stage are distinct. COMPLETE means required obligations were satisfied and publication committed; business outcome can be RANKED, NO_ELIGIBLE or NO_EDGE. A data-limited unfinished artifact cannot be marked complete. User changes create a new revision/child run, preserving the original decision cutoff.

Task states PENDING, READY, RUNNING, RETRY_WAIT, SUCCEEDED, FAILED, BLOCKED, CANCELLED. Dependencies belong to same run; reject cycles. Claim eligible rows using transactionally fenced leases with stable logical task keys. Use a consistent run-then-task lock order across claim, completion, cancel, reclaimer and budget writes. Claim creates attempt record and reserves resources atomically. Network/model work executes after commit, outside DB locks. Heartbeat extends valid lease only. A stale fenced result cannot mutate state after reclaim or cancellation. Retry reads may make repeated provider calls, so deduplicate committed outputs and persist actual usage.

Persist immutable requests, snapshots, work items, dependencies, attempts, budget reservations, run events, tool calls, claims, evidence, candidate decisions, report revisions and user ledger entries. Run event seq is monotonic and allocated transactionally. All user/API reads and persisted artifacts belong to owner scope.

Provide worker and scheduler process entrypoints, readiness/heartbeat checks, safe reclaim and recovery, explicit error classifications, bounded backoff and resource limits. Do not tie execution to HTTP request or browser lifetime. Use no competing durable-state framework.

### B4. Supervisor and subagents

Each subagent task gets a role, parent run/task, exact instrument scope, allowed tools, as-of, snapshot ID, evidence obligations, dependency list, model role, token/call/provider budget and deadline. Delegate via typed supervisor service, maximum depth one initially. Children cannot recursively spawn or broaden rights. Use independent I/O/calculation tasks concurrently, with a globally limited single local-model inference lane by default.

Subagent outputs contain typed evidence/claims, calculation references, conflicts, missing fields, proposed follow-ups and actual usage. Fan-in checks run/instrument/snapshot scope, deduplicates sources, identifies contradictions and is deterministic regardless of child completion order. Required missing results schedule bounded targeted repair; optional evidence gaps remain explicit. Implement status and safe summary events for UI. No hidden chain-of-thought is published.

### B5. Model and tool gateway

Implement provider-neutral completion adapter supporting local Ollama or compatible inference and scripted FakeLLM. Confirm installed model and schema/tool capability with actual local fixtures before enabling it. Keep configured paid provider routes disabled. Use an owner-approved optional free hosted path only if data processing and quota entitlement allow the exact payload.

Each tool has typed arguments/result, version, domain scope, authorization, as-of, evidence/quality metadata, deadline, idempotency key and resource usage. Tool registry maps approved names to explicit handlers; no arbitrary SQL, shell, file path, URL, credentials, execution APIs or free-form code. Source rights are checked at acquisition, artifact reading, citation/display and model egress. Model follows only validated tool responses; malformed outputs receive bounded corrective retry; tool exceptions produce typed status. No silent fallback to unqualified models.

Use schema and narrow context assembly from frozen facts, pending obligations and source fragments. Preserve compact rationales, not unneeded model internal traces. Judge success by independently verified artifacts, not length of attempt or confidence.

### B6. Evidence, publication and portfolio

Define evidence IDs, source locator, publication time, retrieval time, instrument, snapshot, entitlement, extraction/calculation version and hashes. Require relevant same-run/asset evidence for material factual claims. Verification checks numeric units/value/period, as-of, provenance, coverage, quote status and allocation. Distinguish observed, calculated, interpreted, scenario and validated forecast claims.

Complete report publication is an atomic check and write using verified digest and report version. Replays publish once. Preserve original report on follow-up. Write source gaps and uncertainty in report safely. The scorer and scenario algorithms remain Nemotron's functions.

Portfolio service stores append-only actual transactions with idempotency, correction/reversal, date, qty, price/NAV, currency, costs and report linkage. Mark timestamp/quality and source are explicit. Call Nemotron's pure ledger/P&L calculations; persist and return verified outputs.

### B7. API, persistence and security

Provide typed endpoints described in the original TRD for sessions, run control, status/events, candidates and reports, asset series and evidence, profile/watch preferences, follow-ups and portfolio entries/marks/summary. Auth owner scope is server-derived. REST commands are idempotent and return typed errors; SSE replays seq using a cursor and safely resumes. Ensure no real credentials or market rows in remote development sessions. Test owner scoping, URL/size limits, data-rights destination gates, CSRF as applicable, malformed payload and prompt-injection boundaries.

## Part C. Implementation milestones and proof

| Milestone | Required output |
|---|---|
| G0 | Shared repository and tested contract baseline; manifest, worktree launch locations and generated artifacts |
| C1 | Database/run/task state and queue, lease/reclaim, pause/resume/cancel tests |
| C2 | Tool registry, fake/local model adapter, bounded budgets, scoped subagent fan-in and tool tests |
| C3 | Evidence/claim storage, completion verifier, immutable reports, synthetic engine integration |
| C4 | API and portfolio service, event replay, end-to-end shared fixture; lane handoff |
| G2–G3 | Review sequential integrations and full-system verification, then authorized live-provider/model qualification |

### Acceptance tests

- CORE-G01: Blank PostgreSQL, migrations, contract schema snapshot, generated TS type consistency and fixture smoke pass.
- CORE-01: Two workers race; one logical task outcome, no duplicate successor/report; test expiry/reclaim and late stale result.
- CORE-02: Crash before tool, after response and before commit, and immediately after commit. Restore from committed artifacts.
- CORE-03: Concurrent budget reservation cannot exceed limit; paused/cancelled worker cannot admit new work; partial result remains inspectable.
- CORE-04: Scoped child tasks, dependency cycle rejection, wrong run/candidate result, deterministic fan-in, dedupe/conflict repair and no recursive privilege escalation.
- CORE-05: Invalid tool/schema, malformed source, unauthorized data egress, prompt-injection source and fabricated evidence are blocked.
- CORE-06: Post-cutoff evidence, wrong issuer/unit, stale mark, unavailable mandatory observation and infeasible allocation fail completion gates.
- CORE-07: Valid no-eligible/no-edge report, partial/blocked status, immutable revision, report replay exactly once.
- CORE-08: Session/portfolio ownership, API idempotency, SSE replay after reconnect, no secret leakage.
- CORE-09: Synthetic complete run and actual recorded transaction example match the shared fixture exactly.
- CORE-10: Integrate three branches and verify all original PRD categories and paths in a clean local stack, including real browser acceptance. Separate authorized live-data and actual selected-model smoke tests; report access limitations if blocked.

Do not count a test as passed unless executed. Unit fixtures alone cannot prove SQL concurrency or browser integration.

## Part D. Skills, tooling and handoff

Required: filesystem, terminal, Git, Python/pytest, executable PostgreSQL test environment, OpenAPI generation, Node/typecheck and browser smoke for final integration. Recommended existing Codex skills: using-git-worktrees, test-driven-development, systematic-debugging, verification-before-completion, review, plan-eng-review and relevant official documentation lookup. Use them only when applicable. No external MCP is mandatory. Use local DB commands and source docs instead of untrusted broad network connectors.

Candidate upstream reuse: FinRobot numeric-grounding ideas, TradingAgents graph handoffs, Oh My Pi goal-state tests. These are references, not dependencies. Pin exact upstream SHA and license, copy minimal licensed portions only after inspection. Authority stays in the project's Python state/schema/verifier implementation.

Before claiming G0 or later completion, produce baseline manifest, actual commands/results, local commit hash, worktree paths, ownership, known gaps and next dependency. For CORE delivery produce handoffs/core/STATUS.md and TEST-RESULTS.md. Before final release verify actual behavior of the integrated system; use [integration guide](INTEGRATION.md). The owner will launch agents using their assigned prompts.
