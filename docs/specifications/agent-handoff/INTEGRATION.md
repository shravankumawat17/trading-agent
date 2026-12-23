# Four-agent integration and release plan

Version 1.0 | 22 December 2026

Use this document after approving the four-agent plan. Implementation work starts only after the owner launches Codex Prompt A. The repository and all code remain local until further authorization.

## 1. Ownership and merge strategy

One Git history, one contract baseline, four isolated worktrees, one integration authority. The baseline owner (Codex) first establishes shared package/toolchain versions, exact typed boundaries and common synthetic cases. It must be possible to run every lane without a paid provider or another lane's live implementation.

```mermaid
flowchart TD
  G0[Codex: contract foundation, shared fixtures and baseline commit] --> G1[Owner launches four worktrees]
  G1 --> C[CORE: engine and API]
  G1 --> D[DATA: data adapters]
  G1 --> Q[QUANT: finance and prediction evaluation]
  G1 --> W[WEB: frontend]
  D --> M[Codex integration branch]
  Q --> M
  C --> M
  W --> M
  M --> O[Offline full-stack acceptance]
  O --> L[Owner-local data and model qualification]
  L --> R[Private usable release]
```

The development harness (Codex, OpenCode, OMO, Antigravity) is not an application runtime dependency. All four branches develop the same application and integrated tests.

### Path ownership matrix

The baseline manifest must map these logical ownership areas to actual paths; names below are the proposed layout.

| Area | Owner | Other agents |
|---|---|---|
| Root instructions, dependency locks, infrastructure, DB migrations | CORE | Request changes through handoff |
| Shared Python/Pydantic contracts, error and status enums, canonical fixture and OpenAPI | CORE | Consume only; propose versioned changes |
| Generated TypeScript API client | CORE generation | WEB consumes; no manual schema edits |
| Instrument identity schema and rights service | CORE | DATA supplies provider mapping and source policy metadata |
| Ingestion connectors, parsers, source capabilities/fetchers | DATA | CORE consumes, QUANT consumes normalized observations |
| Quant/math, screen, assets, allocation and evaluation | QUANT | CORE calls; DATA and WEB consume outputs via contracts |
| Portfolio pure value/lot calculations | QUANT | CORE ledger persistence, API and transaction control |
| Runtime/model/tools/verification/evidence and all API routes | CORE | DATA and QUANT provide stable service implementation |
| Web components, routes, styling and browser tests | WEB | CORE owns integration and reviewed generated client |
| Lane-specific tests, fixtures, handoffs | Each respective lane | Review shared fixture changes centrally |

Data acquisition and data rights boundary: DATA declares provider capabilities, terms references, intended authorized acquisition and source facts. CORE grants or denies actual acquisition/processing/egress via shared policy. No adapter or model bypasses authorization.

## 2. G0 launch instructions for owner

1. Choose a local implementation directory or existing intended repository, open it in Codex, select Sol and paste the first prompt in [CODEX-PROMPT.md](CODEX-PROMPT.md).
2. Let Codex scaffold and test a small baseline. Do not launch other coding sessions to edit before it hands off a valid G0 commit. Framework package installation is delegated to this baseline step, and versions are pinned.
3. Read docs/contract-baseline.md and G0 local tests. Verify the commit SHA, the paths for CORE/DATA/QUANT/WEB worktrees and version of generated API. Test commands must be executable; no required paid service.
4. Codex sets up distinct local branches/worktrees from the same commit with host-required worktree path/attachment behavior. Existing worktrees and user branches must be preserved. The project root is not the shared place for simultaneous file writes.

Illustrative Git operations after G0 has committed, with paths/branch names filled by Codex. These are planning examples, not commands already executed.

```powershell
git status --short
git rev-parse HEAD
git worktree list
# Each worktree uses the same confirmed baseline SHA:
git worktree add -b lane/core  "<CORE_WORKTREE>"  "<BASELINE_SHA>"
git worktree add -b lane/data  "<DATA_WORKTREE>"  "<BASELINE_SHA>"
git worktree add -b lane/quant "<QUANT_WORKTREE>" "<BASELINE_SHA>"
git worktree add -b lane/web   "<WEB_WORKTREE>"   "<BASELINE_SHA>"
```

For Codex-created worktrees follow the installed host's attachment convention. Verify all target paths before creating them. A branch/path already exists: inspect it and use an unused safe location or ask if there is ambiguity; never reset or delete existing user work. The repo's integration branch is separate, created from accepted baseline or current approved main history.

### G0 manifest checklist

- [ ] Baseline commit SHA, repository path, worktree paths, branch names and ownership.
- [ ] Python and Node dependency locks, supported setup commands, local DB/worker startup, fixture-only defaults, read-only provider config placeholders.
- [ ] Canonical import paths and identifiers for all cross-lane contract types.
- [ ] Schema, fixture and API versions, OpenAPI/client generated digest and regeneration command.
- [ ] Synthetic shared INR 5,000 case with expected eligibility/fees/P&L, plus fund and ETF/commodity fixtures.
- [ ] Actual runnable provider/quant/model fakes and frontend mock artifact or server.
- [ ] Unit, contract, integration, browser and type/build commands, expected baseline outcomes with executed evidence.
- [ ] Local port/test DB/artifact directory isolation strategy for simultaneous work.
- [ ] Reviewed shared AGENTS.md and copied role specs.

The baseline manifest is reviewed and accepted before implementation lanes begin. If foundation cannot pass, repair it in CORE while other agents wait rather than generating incompatible systems.

## 3. G1 parallel launch and checkpoints

After G0:

| Session | Open this worktree | Prompt |
|---|---|---|
| Codex | CORE | [CODEX-PROMPT.md](CODEX-PROMPT.md) section B |
| OpenCode | DATA | [DEEPSEEK-PROMPT.md](DEEPSEEK-PROMPT.md) |
| OMO Native | QUANT | [NEMOTRON-PROMPT.md](NEMOTRON-PROMPT.md) |
| Antigravity | WEB | [GEMINI-PROMPT.md](GEMINI-PROMPT.md) |

Each session reads same G0 manifest and common context. Launch in worktree, verify `git rev-parse --show-toplevel` and `git branch --show-current`, then paste its prompt. Use isolated test DB schema/database, port and ignored artifact directory. Avoid running many local inference processes at once; dev coding models may be hosted but engineering input is synthetic only.

The owner can request a brief progress report at any checkpoint using: "Read your handoff status and acceptance matrix. Which criteria have executed passing evidence? What is blocked? Continue the next independent permitted step." Agent records actual changes to its lane status file, then continues unless a dependency genuinely blocks.

### Contract change request protocol

If a lane discovers an interface dependency:

1. Create a request in its own handoffs/<lane>/CONTRACT-REQUESTS.md: contract version, missing/incorrect field or behavior, failing concrete use case/test, proposed backward-compatible change, producer/consumer effects, and needed migration/generation.
2. Finish independent work using existing interface or explicit temporary adapter limited to fixture tests. Do not edit shared schema independently or build a second incompatible state model.
3. Codex reviews with source and test evidence. If accepted, update shared authority in a reviewed contract branch, bump contract version, regenerate client and fixture if appropriate, test producers and consumers, record amendment SHA and migration instructions.
4. Coordinate compatible incremental incorporation of that amendment into all affected lanes. If a change is breaking, stop affected modules and communicate the exact new contract before continuing. Preserve other agent changes. Do not imply approval from lack of response.

### Handoff record template

```markdown
# Lane handoff — <CORE/DATA/QUANT/WEB>

Baseline commit:
Applied contract version and amendments:
Current branch / final local commit:
Owned paths changed:

## Acceptance
- Test ID | requirement | PASS/FAIL/BLOCKED | evidence

## Exact verification
- Command | environment/fixture | exit status | count/output summary

## Integration
- Implemented import/API boundary(s):
- New dependency or reviewed contract requests:
- Migration or generated artifact considerations:
- Upstream source/license/provenance:

## Remaining gaps
- Concrete unverified behavior, why, steps tried, condition to resume.
```

Agents may commit their own changes locally under their launch prompt, after reviewing diff and verifying relevant tests. No other agent merges branch or pushes. If all requirements in one lane are complete, stop for integration rather than modifying another lane.

## 4. G2 integration authority and sequence

Codex receives four final commit SHAs, handoffs and diffs. Confirm all start from baseline or reviewed amendment. Inspect actual code rather than trusting summaries.

Recommended order:

1. Merge DATA after verifying normalization, provider rights/capabilities and synthetic adapter tests.
2. Merge QUANT after verifying deterministic features, screening, allocations, ledger math and golden fixtures against actual contracts.
3. Merge CORE, replacing fixture services with real registered domain implementations using dependency injection. Check any accepted contract amendments, DB migrations and API wiring. CORE fakes remain valid for tests.
4. Merge WEB after ensuring the current generated client and app runtime meet the reviewed OpenAPI and SSE event contracts.

If reviewed dependencies require CORE schema amendments first, integrate the common amendment explicitly and rerun affected tests; do not force outdated merge order. Use clean integration branch. Each reviewed merge can be inspected with Git diff, log and test runs. Handle conflict deliberately. Resolve shared file changes centrally, run tests after each merge, and regenerate generated artifacts from source of truth. Preserve original agent commits and avoid force-push, hard reset or deleting worktrees without authorization.

### Reviewer checklist per lane

- Correct branch/base/version and file ownership.
- No hidden assumptions or mismatch between tests and actual entrypoint.
- No secrets, live portfolio data, made-up data, paywall bypass, undocumented scraping or API hallucination.
- Scope aligns with PRD/TRD; no accidental execution features.
- Actual test commands/results rerun or evidence is clear, and known omissions recorded.
- No acceptance weakening, dummy outputs replacing expected production behavior, silent exception catches, or fixture data in live path.
- Dependencies are justified, pinned, license-compatible; upstream copy provenance and notices exist.
- Code style maintainable, meaningful logs/redaction, no broad unexpected permissions.

## 5. G3 full-stack acceptance

Run offline first on a blank DB and use shared data/model fixtures.

| Gate | Required demonstration |
|---|---|
| INT-01 Setup | Reproducible install, migrations, server/worker/scheduler/web start; health checks |
| INT-02 Equity research | INR 5,000 example from UI/API into durable engine; universe count, exclusion reasons, data cutoff, ranked result, evidence and conservative budget |
| INT-03 Research agents | Scoped parallel roles, multiple independent reports, conflict/dedupe and deterministic fan-in, no unauthorized tool access |
| INT-04 Restart/cancel | Kill worker during task, reclaim and resume; no duplicate commit/report. Pause/resume/cancel and stale lease tested |
| INT-05 Evidence | Wrong asset/unit, future data, fabricated citation, stale/missing required evidence and malicious source tests fail correctly |
| INT-06 ETF/funds | Whole ETF units, mutual fund NAV and fractional/minimum constraints, commodity vehicle/underlying distinction |
| INT-07 Owner experience | Session restore, navigation, SSE replay, actual candidate workspace and evidence/follow-up; complete and partial outcomes visible |
| INT-08 Portfolio | User records actual fixture transaction; INR 3,700 mark and INR 70 P&L before estimated exit fees, rollback/correction and stale status |
| INT-09 Private/zero-cost | No paid fallback, unauthorized acquisition/egress, unsafe external service, secret logging, or trade execution |
| INT-10 Evaluation | Point-in-time replay and benchmark/fees, recorded predictions; no unqualified profit probabilities |
| INT-11 Browser | Real browser against fully merged stack, desktop and small viewport, keyboard, errors, report and portfolios with screenshots |

Fixture-based integrated acceptance is necessary. It cannot establish actual source availability or predictive skill. After this succeeds, separately qualify current authorized data and the actual local model with one known instrument, publication/identity checks, source rights, quote/NAV/statement coverage and model schema/evidence accuracy. Real market-data payloads and user holdings remain owner-local. If token, source rights, usable hardware or free model quota is unavailable, deliver precise partial capability and pending gate. No forced investment if evidence is weak.

## 6. Final release report and owner runbook

Codex provides local release commit SHA, how to run the full web application and its local services, environment variables with placeholders only, authorized-source setup steps, start/stop/test commands, actual test results and demonstrations, known data/model limitations, open forecasting/evaluation work and rollback/recovery instructions. Keep code, fixtures and docs versioned. Preserve four worktrees until owner explicitly chooses cleanup. No remote repository push, public sharing, data export, or deployment is part of this private release.

## 7. Schedule and failure recovery

The project spans multiple weeks, with G0 preceding parallel work. DATA and QUANT contract/pure tests can proceed independently. WEB uses fixture responses until integration. CORE loses no time waiting on real data while stable fakes exist. Update lane checkpoints periodically so any model quota interruption can resume without losing context. If one lane is delayed, review/merge independently passing modules in safe order while preserving final G3 completeness. The owner may use another approved model inside an unfinished lane with the same branch, docs and handoff record, rather than restarting the work or reassigning overlapping ownership.
