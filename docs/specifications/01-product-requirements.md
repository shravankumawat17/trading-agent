# Indian Investment Research Agent
## Product requirements document (PRD)

**Version:** 1.0 | **Decision date:** 22 December 2026 | **Status:** Implementation baseline

**Intended reader:** Product owner, Codex engineering agent, and agents implementing isolated product features.

## 1. Executive decision

Build a private, browser-based Indian investment research environment. A single owner describes an investment objective, starts a persistent research session, examines a ranked list of feasible investments, opens deep research workspaces for individual assets, challenges the analysis through chat, and records investments made elsewhere. The application continues to track the investment and the original research thesis.

The core product is the research engine. It owns the workflow, data retrieval, investment screening, financial calculations, research delegation, evidence quality, comparison, and publication gates. A reasoning model is one interchangeable component. The engine establishes whether the research is complete and records the basis for a verdict.

The explicit product decisions are private use indefinitely, web first, and a target of zero incremental data and inference subscription cost. The initial instruments are Indian cash equities, ETFs and open-ended mutual funds. Commodity investment is represented through eligible commodity ETFs and funds, especially gold and silver; equity derivatives, commodity futures and physical commodity execution are separate future capabilities.

The product should pursue opportunities with an explicit investment objective. It should produce blunt, interpretable conclusions based on the available evidence, including rankings, attractive alternatives, downside risks, and when a specific candidate appears superior. It can identify a preferred allocation when requested. Return estimates require demonstrable methods and uncertainty. Profit cannot be guaranteed; the research objective is better decision quality and a measurable ability to identify opportunities after costs.

## 2. Product problem and opportunity

General-purpose chat interfaces can research individual securities, but the owner needs a repeatable workflow across thousands of potential instruments, several investment horizons, and heterogeneous data sources. A plain conversation does not inherently maintain an instrument universe, preserve excluded candidates, perform comparable calculations, reconcile historical information available at each decision date, or track outcomes across weeks.

Broker applications primarily facilitate execution and account management. This application provides a research workspace and manually recorded portfolio, with decisions and evidence independently inspectable. Trading occurs through the owner's existing broker.

The desired experience is a long-running research session that behaves like an agent with an objective. It completes a planned sequence of research obligations, revisits issues when evidence conflicts, delegates independent investigations to child agents, and can be resumed from saved progress. The user accepts a meaningful research duration and may continue using other chats while work proceeds.

## 3. User, assumptions and scope

### 3.1 Primary persona

The owner is a beginner Indian investor or trader with modest INR capital, an interest in understanding investment trade-offs, and a desire to develop the application as a solo builder. The owner can obtain a broker's private read-only market-data token and run a browser locally. The owner may record transactions manually, inspect calculations, and research multiple competing opportunities.

### 3.2 Release boundaries

| Decision | First release |
|---|---|
| Audience | One authenticated owner, with personal research profiles |
| Platform | Responsive browser application, desktop-first layout |
| Markets | India, INR, primarily NSE equities and eligible ETFs |
| Funds | Open-ended Indian mutual funds, with scheme/plan/option identity |
| Commodity exposure | Gold/silver and other eligible commodity ETF or fund instruments |
| Execution | Manual external brokerage transactions |
| Data | Permitted private APIs, sanctioned imports and permitted primary sources |
| LLM | Local-first, interchangeable model adapter, tool-capability evaluation |
| Budget | Zero paid subscriptions by default; explicit opt-in for any future spend |
| Research | Persistent, asynchronous goals with parallel bounded subagents |
| Training | Optional research experiment after evaluation; no dependency on custom model training |

### 3.3 Non-goals

- Native Windows, Android or iOS applications in the first release.
- Placing orders, moving money, accessing brokerage order APIs or handling credentials for execution.
- Intraday high-frequency trading, leveraged products, options strategies, margin and physical commodity delivery.
- Public or multi-tenant SaaS distribution under private personal-data entitlements.
- Arbitrary autonomous shell, browser or web execution using access to secrets.
- Promises of profit, fixed monthly return targets or precise predictive probabilities without measured validation.

These boundaries reduce the development burden while preserving the intended research, ranking and conversational experience.

## 4. Product architecture and experience

### 4.1 Workspace shell

The primary interface is a chat-oriented research workspace. A persistent left navigation displays research sessions, asset workspaces, portfolio and settings. The central panel presents the user's original request, research milestones, results and subsequent messages. An adjustable secondary panel or linked tab displays the active asset dashboard or source document. Use an original design and accessible controls.

Research sessions can continue while the owner navigates to another session. The owner can observe active subagents, open completed findings, pause, cancel or resume work, and change the research request through a new revision. Earlier results remain accessible with their original data cutoff.

### 4.2 Guided intake before research

The initial research form is deliberately structured. The conversational input remains available for business context and custom instructions.

| Field | Validation and semantics |
|---|---|
| Capital | Required positive INR amount, Decimal precision, includes proposed costs |
| Asset class | Equities, funds, commodities, or a selected combination |
| Holding horizon | Calendar duration or explicit target date, translated to the relevant market sessions |
| Objective | Highest estimated net upside, probability of positive return when calibrated, risk-adjusted return, or capital preservation |
| Risk preference | Low, moderate, high, or explicit acceptable loss amount |
| Scope | All eligible assets, selected sectors/themes, or a named company/scheme |
| Diversification | Single asset allowed, diversified basket preferred, or user-specified concentration |
| Constraints | Minimum liquidity, excluded sectors/assets, position cap, existing holdings consideration |
| Additional text | Natural-language request, interpreted into visible constraints; ambiguous instructions prompt clarification |
| Research depth | Quick, standard or deep; defaults to standard with resumable continuation |

An input such as INR 5,000 for one month is a concrete research contract. The engine derives the valuation entry interval, candidate affordability, target trading sessions, and cost scenario. It retains eligible long-term companies where evidence also supports the short horizon. For a fund, minimum subscription, exit-load rules and redemption timing determine feasibility.

### 4.3 Research progress and delegation

The interface presents real stage states sourced from the engine. Display discovered candidate count, hard-filtered count and reasons, deferred candidates, research coverage, active tasks, completed tasks, source failures, last checkpoint and budget consumed. Subagent cards show scope (for example, banking fundamentals), task status, elapsed time, evidence counts and a concise finding when complete.

The model may recommend a subagent to investigate a particular question. The supervisor validates the task, issues a constrained tool scope and budget, and merges typed findings. User-created follow-up investigations use the same delegated execution mechanism. The owner can stop or restart an individual research task and view the evidence used.

Progress should use stages and counts. A percentage, where shown, measures known obligations completed as of the current plan; scope can expand and the owner can inspect why.

### 4.4 Results workspace

The first screen answers the original question directly. It includes the investment objective, as-of time, final coverage summary, ranked options, rationale, feasible quantity or units, proposed capital allocation, estimated costs, key catalysts, downside scenarios, confidence/uncertainty, and alternatives including cash where appropriate.

For each candidate the owner can inspect:

- Why it qualified under the requested amount, horizon, asset class and constraints.
- How it ranks against alternatives on comparable dimensions.
- Which sources and computations support each material statement.
- What conditions would invalidate the thesis and which evidence is missing.
- How its estimated rank changed during research.
- Which candidates were excluded on hard rules, deprioritized by screening or left unresearched due to coverage.

The user can request a specific asset even when the broader screen excludes it. In that case provide an independent diagnostic with explicit feasibility reasons. The user can select an alternative and ask what would have to change for it to rank higher.

### 4.5 Asset research dashboard

Equities and ETFs display price charts with zoom, period switching, candle data and available volume overlays. Mutual fund dashboards show NAV and total-return history, category comparisons and fund-specific metrics. Price and NAV semantics are explicit.

Each asset workspace includes:

| View | Expected content |
|---|---|
| Snapshot | Identity, last mark, source time, liquidity and horizon |
| Historical performance | Relevant windows, normalized relative returns, drawdown, rolling returns |
| Technical analysis | Trend, momentum, volatility, volume, support/resistance observations with methodology |
| Business or fund | Financial statements and ratios, or fund mandate, expense, portfolio concentration, benchmark |
| Sector and peers | Applicable peer set, normalized comparison, relative valuation and exposure |
| Events | Dated disclosures, earnings, regulatory events and macro/industry drivers |
| Scenarios | Bull/base/bear assumptions, potential outcomes, costs and uncertainty |
| Selection explanation | Screening trail, near misses, rank factors and cited evidence |
| Evidence | Clickable primary source, publication time, entity identity, extraction references |
| Conversation | Follow-up questions linked to this report and its immutable snapshot |

Financial metrics vary by business type. A bank's net interest margin and asset quality are more meaningful operational indicators than generic industrial leverage comparisons. ETFs need tracking difference, tracking error, liquidity and premiums/discounts; debt funds need interest-rate/credit exposure, duration and liquidity where disclosed.

### 4.6 Investment tracker

The owner records any actual transaction, regardless of whether the research engine suggested it. Required information includes instrument, units or shares, actual execution price/NAV, date, amount/costs, and optional link to an original research result. An entered amount alone is insufficient for accurate holdings unless units are derived from the actual execution details and confirmed.

The dashboard displays invested capital, remaining cash where tracked, current mark, realized and unrealized P&L, total return, transaction history, dividends/redemptions recorded, valuation timestamp and stale-data state. The owner can add purchases, sales, cash-flow events and corrections with an audit trail. Mutual funds use the most recent confirmed NAV with a visible as-of date rather than an intraday quote.

Portfolio follow-up research compares the original thesis with new evidence and alerts the owner to material changes. The owner may start a new session for an existing investment, with portfolio exposure considered if authorized by their chosen profile. The agent never interprets a displayed forecast as confirmation that an order executed.

## 5. Business rules and research behavior

### 5.1 Eligibility, reduction and ranking

Hard exclusion criteria are objective and reproducible: wrong asset class, inactive/ineligible security, inadequate capital after fees, incompatible product restrictions, unavailable required quote/identity, or explicit user exclusions. Every exclusion has the rule, data timestamp and source.

Performance history, sector outlook, momentum, valuation and qualitative risks are soft screening or ranking signals. They carry evidence and rationale. Allow a long-term strong asset to rank for a short holding horizon when near-term evidence justifies it. Commodity spot prices are contextual references, while tradable ETF or fund units are selected as candidates.

The broad screen is software-driven and applied to the entire accessible candidate universe. Reasoning agents investigate the selected subset, analyze contradictions and propose additional candidates if justified. The remaining universe has a recorded disposition. The report states the count and coverage; ranked selections are optimum under the explicitly evaluated objective, constraints and candidate set, rather than a proof of real-world global optimality.

### 5.2 Investment horizon

| Horizon | Primary research emphasis |
|---|---|
| Days to one month | Price/volume behavior, tradability, catalysts within the window, event dependence, volatility, fees |
| One to twelve months | Earnings revisions, operating trends, valuation, forward catalysts, sector cycle |
| Multi-year | Business durability, cash flows, competitive advantages, management, capital allocation and valuation |

These are configurable evidence weights and coverage policies. The engine adjusts the research obligations by instrument and horizon. A fund with high exit load or restrictions is excluded or penalized according to actual user constraints and redemption assumptions.

### 5.3 Verdict and forecast presentation

The product provides candid recommendations where supported by evidence. A result may favour a specific asset or basket, identify an entry condition, suggest waiting, or show that the available options are weak relative to the requested goal. The owner can ask for a single preferred choice. The report distinguishes historical measurements, modeled scenarios, evidence-based judgments and assumptions.

The app may show projected return ranges and probabilities when the underlying model, test period, sample size, uncertainty and calibration are available. Otherwise it shows conditional scenarios and explicitly labels probabilities unavailable. Forecast values are never inferred from the model's verbal confidence. The report shows gross and estimated net outcomes, and the loss scenario in INR for the selected amount.

The research engine can revise a verdict when new data arrives. It must retain the original frozen recommendation as a record rather than rewriting history.

### 5.4 Data availability and rights

All sources need a registry carrying acquisition method, permitted storage/use, display rights, model processing/egress status, attribution and freshness. The initial architecture uses private research entitlements and keeps source data local when remote-model processing rights are unconfirmed. The owner can enable permitted source connectors and import authorized data. A source failure results in visibly reduced coverage or a blocked research obligation.

Upstox documents private market-data storage and ML research under its API usage policy. NSE's website and market-data usage terms need separate treatment; automated extraction or redistribution must not be assumed authorized. The engine uses documented or permitted access methods and sanctioned imports. AMFI's NAV reporting and applicable terms determine its acquisition method. The first release requires no public distribution capability. [R1][R2][R3][R4]

## 6. Functional requirements

Priorities are P0 (core release gate), P1 (complete first-release workflow) and P2 (follow-on). Core milestones can use a narrow pilot universe before broadening.

| ID | Priority | Requirement and observable result |
|---|---|---|
| FR-01 | P0 | Start a session with validated objective, INR capital, asset classes, horizon and scope; persist an immutable intake revision. |
| FR-02 | P0 | Resolve instruments to a stable identity across symbols, exchanges, scheme variants and providers. |
| FR-03 | P0 | Ingest permitted data with source, published/observed time, freshness, use rights and quality indicators. |
| FR-04 | P0 | Create a versioned research plan with asset/horizon-specific obligations and configured budget. |
| FR-05 | P0 | Screen the accessible universe; persist each candidate with exclusion, deferral, shortlist or coverage-gap reason. |
| FR-06 | P0 | Compute reproducible features, financial ratios, risk metrics and cost estimates from typed inputs. |
| FR-07 | P0 | Delegate independent research tasks to scoped subagents, merge evidence and detect conflicts. |
| FR-08 | P0 | Persist stage state, events, task attempts, checkpoints, budget, cancellation and continuation. |
| FR-09 | P0 | Support permitted research tools through validated schemas, capability scopes and provider rate limits. |
| FR-10 | P0 | Verify material numerical claims, source citations, publication timestamps, affordability and coverage before completion. |
| FR-11 | P0 | Return ranked candidates and feasible allocations with alternatives, assumptions and limitations. |
| FR-12 | P0 | Expose partial/blocked/budget-paused outcomes and resume or revise explicitly. |
| FR-13 | P1 | View equity, ETF, fund and commodity-exposure workspaces with appropriate chart types and metrics. |
| FR-14 | P1 | Chat with the original session or a candidate and launch a scoped follow-up investigation. |
| FR-15 | P1 | Compare selected and excluded candidates on normalized metrics, reasons and research depth. |
| FR-16 | P1 | Record actual transactions, cash events and corrections; calculate current and historical P&L reproducibly. |
| FR-17 | P1 | Persist user-controlled research profiles, watchlists and investment constraints. |
| FR-18 | P1 | Preserve frozen verdicts and label outcome dates, mark assumptions and realized benchmark-relative performance. |
| FR-19 | P1 | Provide a manual refresh and optional local scheduled data sync for watchlist holdings. |
| FR-20 | P2 | Produce user-requested research export (Markdown/PDF/JSON) from the same verified report artifact. |
| FR-21 | P2 | Add evaluated predictive ranking models and historical point-in-time backtests as optional research capabilities. |
| FR-22 | P2 | Add richer local embeddings, reranking, additional licensed sources and full historical news coverage if available. |

## 7. User stories and acceptance criteria

### US-01. Start a research job

As an investor, I can specify amount, category, horizon and constraints so the application investigates the relevant investments.

- Invalid or ambiguous input is identified before queueing.
- A valid request creates a durable run with a stable identifier and immutable input revision.
- Reloading the browser and returning to the chat shows the same run state.
- The user can submit a named asset and receive a diagnostic even if it is unaffordable.
- Verify form validation and resume in a browser.

### US-02. Inspect screening

As an investor, I can see why a candidate was retained or excluded.

- Each accessible candidate stores a disposition and reason.
- Whole-share cost includes estimated fees, ETF lot constraints where applicable, and fund minimums are handled separately.
- Missing data produces an evidence gap and does not silently generate a favorable score.
- A named candidate can be investigated without overriding hard allocation constraints.

### US-03. Follow the agents

As an investor, I can observe the supervisor and delegated research tasks.

- The run exposes status, evidence count, budget and child task summaries.
- Two independent eligible tasks can execute concurrently under configured limits.
- Child completion is reconciled by the supervisor without duplicates.
- A failed worker can retry from the saved task state.
- Browser disconnection does not terminate the job.

### US-04. Receive a ranked report

As an investor, I can inspect and compare a shortlist that addresses my objective.

- The report states the evaluated universe, data cutoff and comparison method.
- Every material financial figure has a traceable computation or evidence record.
- Allocation totals remain within the capital and satisfy the selected asset constraints.
- Preferred, alternative and cash/hold scenarios are available where meaningful.
- Unverified probability estimates are suppressed; conditional scenarios have assumptions.

### US-05. Investigate one candidate

As an investor, I can open an asset report and question why it ranked higher than its peers.

- The workspace displays chart, appropriate fundamentals, comparative metrics, catalysts and risks.
- Peer and rejected-candidate comparison identifies differing research depth.
- Each chart includes the data units and timestamp.
- The new conversation references the original run and can spawn additional scoped tasks.
- Verify navigation, source opening and loading states in a browser.

### US-06. Pause, resume and recover

As an investor, I can interrupt or continue research without losing completed work.

- Pause stops scheduling new tasks and checkpoints completed tasks.
- Resume continues outstanding obligations; completed work is not regenerated without reason.
- Cancellation stops new work, and existing artifacts are retained with cancelled status.
- A failed source or exhausted model quota is visible with next actions and available partial evidence.

### US-07. Record external holdings

As an investor, I can record what I actually bought elsewhere.

- A confirmed transaction includes instrument, quantity, execution price and date.
- A repeated request with the same idempotency key creates one transaction.
- Current mark and P&L reconcile with the transaction ledger and distinguish stale data.
- Fees and dividends are represented consistently, and an incomplete entry is labeled.
- Verify portfolio editing and P&L presentation in a browser.

### US-08. Audit past recommendations

As an investor, I can learn from earlier decisions.

- Reports are frozen with data/model/workflow versions and selected assets.
- On the target date, outcome calculation uses the stated execution convention and records the benchmark.
- A follow-up report never overwrites the prior recommendation.
- Evaluation separates a research-quality failure, forecast miss and data limitation.

## 8. Release and quality criteria

The engine is approved for use only after repeatable acceptance testing on fixed source fixtures, live private-provider checks where authorized, and simulated crash/restart testing. The research job must make its own status visible; the browser is independent of job lifetime.

| Metric | Initial release target |
|---|---|
| Numerical consistency | 100% of required values in deterministic golden fixtures |
| Allocation integrity | No infeasible quantities, negative remaining cash or duplicate trades in tests |
| Evidence integrity | 100% of material factual claims carry resolvable evidence or an explicit missing-data marker |
| Research completeness | Every applicable required obligation satisfied or surfaced as blocked in partial output |
| Recovery | Restart during each critical stage preserves completed work without duplicate logical publication |
| Tool controls | All invalid schema, unauthorized tool scope and stale-data cases rejected in fixtures |
| Subagents | Every delegated result attached to the correct task and run; no orphaned active child status |
| Performance | Pilot-universe screen p95 under 10 seconds from cached daily features on owner hardware, measured before setting wider targets |
| Cost | No automatic paid data or inference calls under the default zero-cost configuration |
| Evaluation | Baseline comparisons and walk-forward backtest reported before claiming forecast skill |

These are engineering and research-quality targets. Actual returns are measured in the ledger and are not release guarantees.

## 9. Rollout plan overview

1. Establish schemas, financial units, source registry, private entitlements and deterministic test fixtures.
2. Build the durable backend research engine and CLI driven by fixtures, then connect a permitted broker adapter.
3. Implement equity screening, evidence, calculation, a single model adapter and supervisor/subagent execution.
4. Prove recovery, report validation and candidate explanations on a small pilot universe.
5. Extend asset-specific criteria to ETFs, commodity exposure and mutual funds; validate NAV and costs.
6. Expose the browser chat/workspace interface, portfolio transaction ledger and dashboards.
7. Build evaluation artifacts, longitudinal research outcomes and optional predictive experiments.
8. Expand the universe and research sources only after acquisition, licensing, data quality and hardware capacity have been verified.

The companion TRD specifies the actual engine contracts, module boundaries, API shapes, state machine, persistence and test plan. The build playbook defines work packages and implementation gates for Codex and delegated coding models.

## 10. Remaining configuration decisions

The owner may refine these before implementation: available GPU/VRAM and storage, preferred initial local model, authorized broker account/token, maximum research-job budget and the pilot universe. The default product design remains model-agnostic and private. No paid provider is enabled automatically. Exact market-data terms, API availability and coverage are verified during connector qualification.

## 11. Source register

- [R1] Upstox API Usage Policy. Private storage and ML research conditions. https://upstox.com/developer/api-documentation/api-usage-policy/
- [R2] NSE Data Sharing and Usage Policy. https://www.nseindia.in/static/market-data/nse-data-policy
- [R3] NSE website Terms of Use. https://www.nseindia.in/static/nse-terms-of-use
- [R4] AMFI NAV Download and terms. https://www.amfiindia.com/net-asset-value/nav-download ; https://www.amfiindia.com/terms-of-use
- [R5] Upstox Analytics Token. https://upstox.com/developer/api-documentation/announcements/analytics-token/
- [R6] SEBI Master Circular for Research Analysts (2026). Public service considerations only; this product is private. https://www.sebi.gov.in/sebi_data/attachdocs/feb-2026/1770375507051.pdf
- [R7] Yao et al., ReAct (ICLR 2023). https://arxiv.org/abs/2210.03629
- [R8] Chen et al., FinQA (EMNLP 2021). https://aclanthology.org/2021.emnlp-main.300/
- [R9] Islam et al., FinanceBench (2023). https://arxiv.org/abs/2311.11944
- [R10] Debenedetti et al., AgentDojo (2024). https://arxiv.org/abs/2406.13352

