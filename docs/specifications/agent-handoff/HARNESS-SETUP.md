# Harness setup and tool requirements

Version 1.0 | Checked 22 December 2026 | All four development agents

This is a setup plan. No tool installation, model configuration, credential import or provider call is performed by this document. Recheck current model listings, local tools and account quotas at implementation startup.

## 1. Model allocation and justification

| Coding lane | Harness/model | Why allocated here |
|---|---|---|
| CORE | Codex, GPT-6.2 Sol | Existing coding environment and tool-driven review; highest blast-radius work includes persistent workflow invariants, contract coordination and integration. |
| DATA | OpenCode, DeepSeek V4.1 Flash | Large structured coding workload with independently testable API adapters, parsers, fixtures and data quality checks. OpenCode supports project instructions and local tool selection. |
| QUANT | OMO Native, NVIDIA Nemotron | Bounded reasoning and verification workflow with deterministic financial algorithms and golden tests. OMO supports persistent sessions and orchestration, which must remain in this lane. Exact model/provider still requires qualification. |
| WEB | Antigravity, Gemini Helium | Antigravity provides browser integration and visual iteration. Gemini Helium is documented for focused, high-frequency coding tasks and parallel execution, making it a practical UI choice. |

Vendor benchmark numbers are not directly comparable across these models/harnesses. The assignment is based on the actual work's boundaries, verifiability, and documented tools. All agents require tests, and Codex remains the integration reviewer.

## 2. Prerequisites on the owner's Windows machine

The planning environment found executables for Codex, OpenCode, OMO Native and Git. OMO reports `omo 5.1.119` with engine `senpi 2026.12.14-2`. Antigravity was not verified by a terminal executable check; the owner can use its installed app/IDE. No model provider entitlement or actual free quota was tested.

Check and record versions of available tools locally. These checks are examples; run only commands installed for the relevant lane.

```powershell
git --version
python --version
node --version
npm --version
docker --version
docker compose version
codex --version
opencode --version
omo --version
omo --help
```

Use G0 pinned dependency commands, not unreviewed latest packages. Local PostgreSQL is required for real durable engine tests. Docker Compose is convenient where available; Codex may use local installation if it keeps equivalent test isolation. The web lane needs a local browser and browser-test capability. Require enough available RAM/disk for project dependencies, DB fixtures and browser process.

The current machine has approximately 16 GB RAM and integrated Intel graphics, and several local Ollama model tags were found previously. Large Nemotron weight files plus context usually exceed practical local capacity. This is a **coding-model allocation**, not a commitment to run the 30B/60B application inference model on the same laptop. At runtime, all project-specific reasoning uses the application-owned model gateway, with fake/local model and a single inference lane first. Agent development can use the owner's existing permitted free model quotas. No new subscriptions are required by the plan.

## 3. Common tools and minimal MCP policy

| Capability | Required lanes | Suitable implementation |
|---|---|---|
| Filesystem read/write | All | Built-in harness editor scoped to assigned repo worktree |
| Shell/terminal | All | Built-in terminal, explicit command and actual result |
| Git | All | Local Git CLI; no GitHub MCP necessary for local branches |
| Official API/library documentation | CORE, DATA, QUANT, WEB as needed | Browser/official docs or trusted documentation MCP |
| Python/pytest and type/lint | CORE, DATA, QUANT | G0 project environment and commands |
| PostgreSQL test environment | CORE, DATA integration as agreed | Isolated test DB via local SQLAlchemy/psql or Docker; no external DB MCP |
| Node/TypeScript, lint/test/build | WEB, CORE G0/integration | G0 locked project package manager |
| Browser verification | WEB, CORE G3 | Local Playwright, built-in Antigravity browser or trusted local browser MCP |
| Source inspection | Relevant to upstream reuse | Git read-only upstream inspection and pinned source with license |

No extra MCP is required across all models. They can complete their lanes with terminal, files, source docs and tests. Do not give coding assistants broad connectors to personal accounts, browser credential stores, real portfolio databases, paid API services or brokerage tools. If an agent wants an MCP server, document the missing capability, verify official source and configure narrow local/project scope after owner approval. Use no externally hosted telemetry with private data.

Each harness must read the common project context, its lane specification, G0 manifest and AGENTS.md. Keep root instructions short, link to detailed docs and ensure the launch prompt itself includes critical behaviors even if a skill is absent.

## 4. Codex / GPT-6.2 Sol

### Setup

- Launch from the chosen implementation project directory, select GPT-6.2 Sol in the model picker where present.
- Use [CODEX-PROMPT.md](CODEX-PROMPT.md) Prompt A first. Accept verified G0 baseline and worktree paths before starting the other three agents.
- Resume in designated CORE worktree with Prompt B. Use Prompt C only when the four branches are ready for review.
- Codex Desktop worktrees should follow app conventions and be attached appropriately; verify worktree's absolute path and branch. The main shared repo remains integration authority.

### Skill recommendations

Available current Codex environment lists:

- superpowers:using-git-worktrees — isolated checkout workflow.
- superpowers:writing-plans / executing-plans — implementation milestones as appropriate.
- superpowers:test-driven-development — queue, cancellation, evidence and financial regression behavior.
- superpowers:systematic-debugging — diagnose failing verification.
- superpowers:verification-before-completion — actual test evidence.
- review or superpowers:requesting-code-review — review integration diffs.
- plan-eng-review — use for targeted engine design review when planning.

Use names actually available in the new chat; do not depend on optional skills to replace engineering tests. Required tools: Git, filesystem, terminal, Python test suite, test PostgreSQL, OpenAPI generation, generated-client verification, browser for final integration. Optional official docs lookup. No required external MCP.

References: [GPT-6.2 Sol model](https://developers.openai.com/api/docs/models/gpt-6.2-sol), [Codex repository instructions and harness workflow](https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex).

## 5. DeepSeek V4.1 Flash / OpenCode

### Setup

- Open the assigned DATA worktree. Verify with `git rev-parse --show-toplevel`, `git branch --show-current` and G0 manifest before edits.
- Use OpenCode model picker such as `/models` in the applicable installed version. DeepSeek's direct API alias is documented as `deepseek-flash` for availability at time of checking. OpenCode Console currently lists a free V4.1 Flash 1214 entry with catalog ID `deepseek-v4.1-flash-free`. The direct provider API is billed; do not select it unintentionally.
- Check actual enabled provider and model, free quota, and any fallback routes. Model listing may change. In case of quota exhaustion, checkpoint and resume using an owner-approved no-additional-cost route.
- Paste [DEEPSEEK-PROMPT.md](DEEPSEEK-PROMPT.md).

### Skills and MCP

OpenCode discovers root AGENTS.md and project/local skills (.opencode/skills, compatible .agents/skills, and configured sources). The owner's machine has skill directories used by Codex; verify they load and can run under OpenCode before depending on a skill. Recommended categories and known portable local names, when discovered:

- superpowers workflows for test-driven development, systematic debugging, verification before completion and review.
- Backend API-contract and Python data validation skills if installed; otherwise follow DATA acceptance matrix.
- Local HTTP fixtures via installed pytest tooling and standard HTTP mocking, not a broker MCP.
- Primary-doc search or browser. Optional project-scoped MCP for documentation only.

No need for an automation plugin, GitHub MCP, real Upstox account connector or remote database. Ensure the model only sees synthetic API records during development. Do not run actual Upstox requests from a hosted coding agent.

References: [DeepSeek updates](https://api-docs.deepseek.com/updates/), [OpenCode model catalog](https://opencode.ai/docs/console/models/), [OpenCode model selection](https://opencode.ai/docs/models/), [instructions](https://opencode.ai/docs/instructions/), [skills discovery](https://opencode.ai/docs/skills/), [MCP](https://opencode.ai/docs/mcp-servers).

## 6. NVIDIA Nemotron / Oh My OpenAgent Native (OMO)

### Setup

- Open QUANT worktree, inspect Git branch and accepted manifest.
- Installed `omo.exe` is Oh My OpenAgent Native. It is a separate harness from Oh My Pi (`omp`), a candidate architecture precedent mentioned in the original TRD.
- Check `omo --version` and `omo --help`. The installed help exposes `--session <file>`, `--mode <json|rpc>`, `--print` and `doctor`. It did not list a `--model` flag. Use the model/provider chooser or current documented Native configuration. Verify actual provider-qualified NVIDIA Nemotron model and fallback.
- The owner has not specified the exact Nemotron model. NVIDIA has documented models including Nemotron-3.5 Lightning 30B-A3B with tool/structured-output support. That is a candidate, not an assertion of availability or unlimited free access. Select the user's actual enabled Nemotron variant and log its chosen identifier for the lane.
- OMO may route roles and tasks to multiple models. Disable or restrict unapproved fallback/inference routes using the actual current configuration; avoid `omo setup`, global credential migration, update or broad role auto-routing just for this project. Use a single scoped coding session when route configuration cannot be verified. If using `ultrawork` or persistent goals, bind to QUANT worktree, acceptance criteria and allowed resource budget. Do not rely on an endless loop to prove correctness.
- Paste [NEMOTRON-PROMPT.md](NEMOTRON-PROMPT.md).

### Skills and MCP

Verify locally available skill names; upstream OMO describes programming, debugging, data-scientist, review-work and ultrawork capabilities. Use these where present to drive typed algorithms, test design, systematic diagnosis and review. Prefer contained source lookup, Python tests, NumPy/Polars/SciPy or locked alternatives, local evaluation fixtures and financial methodology documents. No real financial provider MCP or code execution against actual portfolio is needed. Optional documentation MCP only.

References: [OMO overview](https://omo.dev/docs), [Native installation](https://omo.dev/docs/install), [OMO upstream](https://github.com/code-yeongyu/oh-my-openagent), [NVIDIA model page](https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b).

## 7. Gemini Helium / Antigravity

### Setup

- Open designated WEB worktree as the workspace, verify Git root and baseline.
- Select Gemini Helium in model picker. Google documents it as available on all plan types, including the free plan, as of 22 Dec 2026. Free usage rate limits and regional availability can vary. Model has documented thinking levels including High and Extra High; choose an appropriate effort for the task and available quota.
- Antigravity app, IDE and CLI are distinct surfaces. Verify browser support on the installed build. Use the built-in browser or documented /browser where available, or G0 local Playwright. Do not enable paid Orchestrator or fallback without authorization.
- Paste [GEMINI-PROMPT.md](GEMINI-PROMPT.md).

### Skills and MCP

Antigravity supports workspace customizations; official docs describe workspace skills in .agents/skills and rules in AGENTS.md/GEMINI.md/.agents/rules depending on discovery, and workspace MCP config at .agents/mcp_config.json. Use actual installed version's discovery and project settings. Do not copy global keys.

Recommended skills if accessible on this machine:

- impeccable and ui-ux-pro-max for visual quality, hierarchy, responsive UX and accessibility.
- vercel:react-best-practices for React implementation review when available.
- superpowers:systematic-debugging and verification-before-completion for test failures and browser evidence.
- Browser/visual QA workflow, component and accessibility tests.

These names are candidate local skills, not guaranteed Antigravity installations. If unavailable, use the exact WEB PRD/TRD and local lint/test/types/build and browser checks. Optional Chrome DevTools MCP restricted to test localhost, or built-in browser. Playwright CLI/tests are sufficient if MCP is unavailable.

References: [Gemini Helium model](https://antigravity.google/docs/models/), [Helium announcement](https://antigravity.google/blog/gemini-helium-in-google-antigravity/), [customization discovery](https://antigravity.google/docs/customization-discovery/), [rules](https://antigravity.google/docs/rules/), [browser command](https://antigravity.google/docs/commands/browser/).

## 8. Portable project instructions

Codex should establish a short root AGENTS.md that points to the authoritative files. Example content (adapt real paths after G0):

```markdown
# Project agent instructions

Read docs/specifications/agent-handoff/PROJECT_CONTEXT.md,
docs/contract-baseline.md and the assigned lane specification.
Preserve project constraints, path boundaries and frozen contracts.
Verify every success with actual commands. Use synthetic data.
No paid calls, brokerage execution, secrets or destructive Git.
Record handoff results and blockers. Codex reviews shared changes.
```

Keep full role workflow in the assigned kickoff prompt and spec, not duplicated in global instructions. Project-specific skills may be introduced later to codify repeatable verification or handoff steps if the owner requests them. Keep their scripts/reference files versioned locally, avoid hidden tool access.

## 9. Model and tool qualification

Before each agent is trusted to edit:

1. Confirm actual workspace, branch, model ID and provider budget.
2. Ask it to read available files and identify its authoritative interfaces from real code/schema. An invented answer is evidence the session context is wrong.
3. Have it execute the baseline lane command and report actual result. Verify required tool accessibility.
4. Begin bounded implementation. Check progress after milestones, including quota interruptions and checkpoint artifacts.
5. Do not use model identity, parameter count, published vendor benchmark, or a harness's autonomous mode as proof of code quality. Tests, source integrity and review determine merge readiness.
