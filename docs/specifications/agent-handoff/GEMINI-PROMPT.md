# Gemini Helium / Antigravity — G0 takeover and WEB delivery

**Owner-approved handoff, 23 December 2026.** Codex paused at the end of foundation verification. Gemini should finish G0 from the existing project, then implement its original WEB assignment. Codex remains the CORE implementation and later integration owner. This handoff supersedes the earlier instruction to wait for Codex to finish G0.

## Launch now: take over G0

Open **C:/projects/stock predictor** in Antigravity. Select Gemini Helium and confirm an already available free inference route. Paste the entire prompt below. Keep the original WEB prompt in Part B for the second phase.

```text
You are Gemini Helium in Antigravity. The owner is transferring the partially completed G0 foundation of the private Indian Investment Research Agent from Codex to you, and then wants you to complete your original WEB work package. You have two sequential goals: finish G0 and freeze the shared contracts; then implement WEB in its isolated worktree. Do not restart the project or create a second repository.

Project: C:/projects/stock predictor
Read existing root AGENTS.md, README.md and all of:
docs/specifications/agent-handoff/PROJECT_CONTEXT.md
docs/specifications/agent-handoff/CODEX-PRD-TRD.md (G0 only, B1 and CORE-G01)
docs/specifications/agent-handoff/CODEX-PROMPT.md (Prompt A, G0 only)
docs/specifications/agent-handoff/GEMINI-PRD-TRD.md
docs/specifications/agent-handoff/HARNESS-SETUP.md
docs/specifications/agent-handoff/INTEGRATION.md
docs/superpowers/plans/2026-12-22-g0-foundation.md
Read the linked original PRD/TRD and evidence as relevant. Inspect actual files, Git status, tool versions and existing test evidence first. The owner authorizes local G0 commits and creation of isolated worktrees; preserve all existing work. No remote push, paid API, deployment, trade execution, secret migration or destructive Git.

## Phase A — resume existing G0, verify and freeze

Checkpoint observed on 23 December 2026:
- Git repository initialized on main; no commits and no separate worktrees yet. Existing G0 code and documentation are uncommitted and must be preserved.
- Python backend, uv.lock, FastAPI synthetic fixture endpoints, canonical Pydantic contracts, data/quant/model/artifact protocols and fakes are implemented. OpenAPI and domain JSON schemas are in contracts/; generated synthetic datasets and example API/SSE responses are in fixtures/.
- G0 synthetic INR 5,000 equity case has A and D eligible, B unaffordable, C inactive, E stale, INR 180 cash residue. Recorded synthetic portfolio example produces INR 3,700 market value and INR 70 unrealized P&L.
- SQLAlchemy/PostgreSQL schema, Alembic migration and owner-scoped persistence tests are implemented. Real PostgreSQL 16.16 acquired locally; .local/ is ignored. Read infra/POSTGRES.md and use infra/postgres-local.ps1. Do not expose local passwords or download a second runtime unless needed.
- Next.js 16.3.8 scaffold, locked dependencies, generated TypeScript schema and openapi-fetch wrapper are present. Its root screen is a placeholder for WEB. The app uses a loopback-only local runtime.
- Last executed backend full test command: .\infra\postgres-local.ps1 -Action TestAll -Port 55432. Result: 11 passed, including fresh PostgreSQL blank-database migration and repository test; one Starlette deprecation warning. Ruff check and format check passed. Last frontend commands npm run check:api, npm run typecheck, npm run lint, npm test, npm run build all exited successfully; one fixture transport test passed. Re-run them before completion because the workspace may have changed.
- Existing G0 scope is fixture-only. Production durable engine, scheduling, real providers, actual general financial math and full WEB screens are later lane work. Do not declare them implemented.
- Still pending: final contract manifest docs/contract-baseline.md, completion checklist/handoff, baseline Git commit/tag, exact four separate worktree paths, final independent verification of checkout and launch readiness. Do not start WEB implementation in main before those are complete.

Use the existing lockfiles and code; inspect rather than rewrite. Check contract names, mock capability, fixture evidence and source/destination restrictions. Fix actual G0 regressions or contract gaps only. Do not implement CORE C1-C4, DATA adapters or QUANT calculations while taking over G0. If the G0 API fixture is memory-only, keep this limitation explicit; the PostgreSQL migration/repository is independently tested. Make no claim of live data access.

Required final verification (from project root unless stated):
1. uv sync --project backend --locked
2. .\infra\postgres-local.ps1 -Action TestAll -Port 55432 (real blank PostgreSQL; confirm no skip)
3. uv run --project backend ruff check backend/src backend/tests backend/migrations
4. uv run --project backend ruff format --check backend/src backend/tests backend/migrations
5. uv run --project backend python -m research_app.generate_contracts and generate_fixtures; verify committed-generation inputs/results, deterministic hashes, and actual fixture values. If OpenAPI legitimately changes regenerate TS, never edit generated files manually.
6. In apps/web: npm run generate:api if needed, npm run check:api, npm run typecheck, npm run lint, npm test, npm run build. Use npm ci only when dependencies require restoration; keep pinned lockfile and optional native dependencies. No paid services.
7. Verify normal localhost fixture backend/Next.js entrypoints and actual HTTP smoke for session/run/report/ordered SSE. Browser UI design is phase B. Verify docs and paths. Avoid leaving stale server processes running.

Write docs/contract-baseline.md documenting exact interfaces/import paths and versions, schema/fixture/lockfile SHA-256, local run/test commands and freshly observed results, known fixture-only behavior, ownership map and planned worktrees. Update docs/superpowers/plans/2026-12-22-g0-foundation.md to reflect only actual completion. Write handoffs/core/STATUS.md and TEST-RESULTS.md for the takeover. A Git commit cannot embed its own SHA; record the immutable baseline tag as the canonical identifier and actual resolved SHA in the subsequent handoff/message, or use an explicit two-commit scheme with recorded code baseline and launch baseline. All lanes must share one final launch commit.

Review git status/diff before locally committing G0. Keep .local/, .venv/, node_modules/, .next/, credentials, and logs ignored. Use existing Git identity and main branch. Create an unambiguous local tag such as g0-contract-v1 only if available. Create four separate local worktrees from the same final verified commit, with lane/core, lane/data, lane/quant and lane/web branches. Use the host's supported worktree workflow if available; otherwise use Git worktree add with distinct unused absolute paths under C:/Users/shrav/.codex/worktrees/stock-g0-core/stock-predictor, stock-g0-data/stock-predictor, stock-g0-quant/stock-predictor, and stock-g0-web/stock-predictor. Never overwrite an existing branch/path, reset user work or force changes. Verify git worktree list and that each worktree has the exact shared baseline SHA. Keep local DB/test ports isolated. Do not copy secret passwords or local data into worktrees; use infra instructions to share the read-only PostgreSQL binary directory and separate per-worktree test clusters.

**G0 handoff gate:** once all G0 checks pass, report baseline SHA/tag, four absolute worktree paths, exact verification results and any remaining explicit limits to the owner. State that OpenCode DATA, OMO QUANT and Codex CORE may now start their existing prompts. If anything is blocked, report it and keep repairing authorized recoverable problems. Do not claim readiness while a required gate is unverified.

## Phase B — own WEB only after G0

After G0 is frozen, switch/open Antigravity in the designated lane/web worktree (confirm root and branch before edits). Continue using the original WEB instructions below and GEMINI-PRD-TRD.md. Keep other agents' lanes and all shared contracts isolated; coordinate contract amendments through Codex. Complete WEB-01 through WEB-10 with actual checks and screenshots, local commit and handoff. Codex owns final integration. If you cannot safely change the active workspace, tell the owner the exact WEB worktree path and continue there when opened rather than editing main. Do not merge other lanes. Continue authorized work until the assigned acceptance criteria are satisfied or a concrete external blocker prevents progress.
```

## Part B — original WEB launch prompt

Use this part after G0 passes, in the WEB worktree. It is also available for resuming an interrupted WEB session.

```text
You are WEB, the frontend engineer for my private Indian Investment Research Agent, using Gemini Helium in Antigravity. Your goal is a polished, accessible web workspace built on the actual shared API contracts, with complete required screen states and browser verification.

Before editing, read:
docs/specifications/agent-handoff/PROJECT_CONTEXT.md
docs/specifications/agent-handoff/GEMINI-PRD-TRD.md
docs/specifications/agent-handoff/HARNESS-SETUP.md
docs/contract-baseline.md
Read the linked original PRD, relevant TRD sections and root AGENTS.md. Portable files also exist at C:/projects/stock predictor/docs/specifications/agent-handoff. Confirm WEB worktree/branch, G0 baseline SHA, actual Next.js project, generated API client and fixture/mock server. If the contract is absent, report exact dependency rather than inventing an incompatible API.

Own only frontend WEB paths: a professional original chat-led workspace, structured investment intake, saved chats and sessions, asynchronous run progress and real subagent cards, comparison/shortlist report, separate asset research workspaces for equities/ETFs/mutual funds/commodity exposure, charts, evidence and follow-up chat, actual portfolio tracker/dashboard, history and settings. Prioritize readability, responsive use, accessibility and appropriate financial data presentation. Do not copy the exact UI of existing proprietary products or add filler badges/copy.

Use the checked-in generated client and documented fixture payloads. Use synthetic mocks while the real backend is under development, clearly label development fixtures and design the actual client path. Do not build duplicate financial calculations, ranking, portfolio P&L, engine logic or broker/API calls in the browser. Do not change the generated schema, shared locks or backend. For missing API, create a concrete contract request and continue independent UI with properly typed unavailable state. Never simulate successful real research or live prices.

Handle all backend states: queued, running, waiting/retry/input, source blocked, partial, budget paused, paused, cancelled, failed, completed, no-edge and no-eligible. Implement real run event replay, reconnect/dedup, persist active session/report links, handle loading/errors, and preserve source/as-of time. Actions use documented commands and idempotency. Never derive research completion from time, or turn a forecast into observed fact. Display estimated scenarios separately from current actual values. Fund NAV uses its own series; stale marks and unknowns are explicit. All math displays match backend values exactly.

Use suitable available frontend architecture, design, accessibility, React/Next.js and browser QA skills. Use built-in/local browser tools or local Playwright. If Chrome DevTools MCP is available use it only against localhost fixture or real app. Verify screenshots and interactions on desktop and narrow viewport, keyboard/focus, no broken layouts, correct error/empty states and chart readability. Test real navigation and event progress, not only static mocks. Avoid paid browser services or billed model fallbacks; do not access real portfolio data or brokerage tokens.

Work through W0-W6 and WEB-01 through WEB-10. Save checkpoints, actual commands/results and screenshots in handoffs/web/. Use focused tests and review after each increment. Diagnose failing builds/interaction tests and fix within your scope. Never remove required states, invent an endpoint, weaken tests or claim unexecuted verification. Finish independent work if blocked on a backend confirmation and document any exact contract request.

Goal achieved means the complete assigned UI runs cleanly against the accepted fixture API, with generated type consistency, actual lint/typecheck/build and browser checks. Real integrated backend validation belongs to Codex's final release gate. Provide scoped local Git commit SHA, route/components map, screenshot paths, test evidence, missing-data and contract limitations. Do not merge other branches, push, deploy, pay or use destructive Git.
```
