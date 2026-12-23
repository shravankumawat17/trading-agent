# Four-agent implementation plan

**Approved by the owner on 22 December 2026.** Implementation begins with a separate G0 launch.

Prepare a coordinated implementation handoff for the private Indian investment research web application. Four coding agents will own separate, testable parts of the application and integrate them into one working product.

## In scope

- The entire product described in the [PRD](01-product-requirements.md), [TRD](02-technical-requirements.md) and [build playbook](03-codex-build-playbook.md).
- Four coding environments specified by the owner: Gemini Helium in Antigravity, DeepSeek 4.1 Flash in OpenCode, NVIDIA Nemotron in Oh My OpenAgent Native (OMO), and GPT-6.2 Sol in Codex.
- A common project context document, detailed task-specific PRD/TRD for each agent, and a ready-to-paste execution prompt for each agent.
- Harness-specific instructions, recommended skills/MCP integrations, prerequisites, ownership boundaries, test gates, dependency handoffs, upstream reuse and a final integration procedure.
- Existing product constraints: private use only, web first, zero paid data/inference by default, Indian cash equities, ETFs, mutual funds and commodity exposure through funds or ETFs. Manual investment tracking and persistent research subagents are included.
- The existing [upstream reuse register](05-upstream-code-reuse.md) is a candidate list. Derived code must retain applicable attribution and pass our local tests.

## Agreed approach

**Codex establishes the foundation first.** The owner has selected a shared Git repository and a frozen contract baseline before parallel development. After that baseline is accepted, four coding agents work on independent branches or worktrees from the same commit. Codex owns contract changes, workflow integration and the final release gate.

## Approved module ownership

| Agent | Responsibility |
|---|---|
| Codex / GPT-6.2 Sol | Foundation, typed engine, persistent workflow, model tools, subagents, evidence verifier, integration |
| OpenCode / DeepSeek 4.1 Flash | Instrument identity, entitlement-aware financial data adapters and ingestion |
| OMO / NVIDIA Nemotron | Quantitative calculations, screening, ranking, portfolio feasibility and finance evaluation |
| Antigravity / Gemini Helium | Browser chat workspace, intake, research dashboards, evidence view and portfolio UI |

## Deferred setup choices

- The exact Nemotron model variant and model-provider entitlement remain configuration choices. OMO Native is installed. Select the pinned model that passes the fixture tests; setup checks are part of the handoff. No change to the architecture is necessary for this choice.
- The owner selected `C:\projects\stock predictor` as the implementation directory. Planning documents have been copied into `docs/specifications/` in that folder.

## Implementation handoff

| Document | Purpose |
|---|---|
| [Shared project context](agent-handoff/PROJECT_CONTEXT.md) | The common project context all four coding agents read, including scope, data, engine, contracts, fixtures and coordination |
| [Codex PRD + TRD](agent-handoff/CODEX-PRD-TRD.md) / [launch prompts](agent-handoff/CODEX-PROMPT.md) | G0 foundation first, CORE engine, and integration phases |
| [DeepSeek PRD + TRD](agent-handoff/DEEPSEEK-PRD-TRD.md) / [launch prompt](agent-handoff/DEEPSEEK-PROMPT.md) | Financial data adapters, quality and provenance |
| [Nemotron PRD + TRD](agent-handoff/NEMOTRON-PRD-TRD.md) / [launch prompt](agent-handoff/NEMOTRON-PROMPT.md) | Deterministic quantitative finance and evaluation |
| [Gemini PRD + TRD](agent-handoff/GEMINI-PRD-TRD.md) / [launch prompt](agent-handoff/GEMINI-PROMPT.md) | Web chat, report workspaces, dashboards and browser verification |
| [Harness setup](agent-handoff/HARNESS-SETUP.md) | Verified model/harness findings, skills, MCP choices and prerequisites |
| [Integration guide](agent-handoff/INTEGRATION.md) | Worktree creation, interface freeze, change requests, merge sequence, release tests and handoff template |

The shared project context and four combined PRD/TRDs are the implementation-facing artifacts. The original PRD/TRD and research remain linked references; the new ownership and execution sequence replaces the earlier single-builder package allocation.

## How the plan proceeds

1. Codex completes and verifies G0 and provides local baseline SHA, four worktree paths, frozen contracts, generated API client, fixture server and shared test commands. This is the only prerequisite for launching the other coding agents.
2. The owner launches four assigned branches/worktrees, each following its own prompt and using synthetic fixtures. The agents run independent acceptance suites and record progress, concrete blockers and final local commits.
3. Codex reviews each lane against the common contract and integrates one reviewed branch at a time. The integrated application passes offline research, queue recovery, quantitative, source-rights, all-category, portfolio and real browser tests before owner-local live data/model qualification.

## Review and approval

Research confirmed model/harness identities and tool capabilities to the extent of official documentation and available local executables. OMO Native is distinct from OMP. Exact NVIDIA model, local provider access and free quotas remain setup checks.

The owner approved the four-agent implementation plan, assignments and Codex-first sequence on 22 December 2026. The first authorized implementation step, when launched, is G0 using Prompt A in the Codex launch file. No other lane begins development until G0 is verified and its baseline manifest and worktree paths are available.
