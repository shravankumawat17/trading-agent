# Gemini Helium — web research and investment workspace

Assigned harness: Google Antigravity | Assigned model: Gemini Helium | Lane: WEB

Read [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md), [original PRD](../01-product-requirements.md) especially sections 4–7, and [original TRD](../02-technical-requirements.md) sections 2–4, 9, 11 and 20. Wait for G0 contracts and generated frontend client.

## Part A. Product requirements

### A1. Outcome

Build the private investor's complete browser experience. The main interface is a persistent chat-led research workspace with a structured initial request, real research progress and subagent cards, expandable results and dedicated asset research tabs. A portfolio workspace maintains a view of actual recorded investments, returns and related research. All economic information, statuses, calculations and reports come through the reviewed backend contract.

The interface should be professional, readable, fast and original. Use data-dense but organized financial layouts, neutral colors, clear typography, useful charts, and consistent accessible focus/loading/error states. The user did not request an imitation of a specific existing proprietary chat or brokerage interface.

### A2. Functional requirements

| ID | Requirement |
|---|---|
| W-01 | Provide a private authenticated owner workspace with accessible session navigation, saved chat history, portfolio and settings. |
| W-02 | Start new research with structured intake and optional free text: capital, horizon, asset category, objective, risk tolerance, sector/instrument restrictions, diversification and constraints. |
| W-03 | Display actual run status, milestones, candidate counts, coverage, active/completed subagents, evidence counts, budget use and user controls. |
| W-04 | Support asynchronous research across navigation and reload; restore run state and replay SSE events without duplicates or fabricated progress. |
| W-05 | Render verified ranked candidates, feasible allocation, comparisons, confidence/uncertainty, source timestamps and partial/blocked/no-eligible/no-edge outcomes. |
| W-06 | Open individual equity, ETF, mutual fund and commodity exposure reports within workspace tabs, with applicable data series and interactive charts. |
| W-07 | Provide source/evidence viewer, selection reasoning, screened-out/deferred candidates and inspectable peer comparisons. |
| W-08 | Support follow-up conversation, focused investigation and new research revision with original artifact preserved. |
| W-09 | Record actual external investments with quantity, execution price, date, charges, related research and correction/reversal actions. |
| W-10 | Display portfolio holdings, recorded transactions, latest mark status, realized/unrealized P&L and research/outcome history. |
| W-11 | Make loading, empty, stale, unauthorized, waiting, cancelled, failed and offline states transparent; user can act appropriately. |
| W-12 | Provide responsive, keyboard-accessible, tested web UI, connected to G0 generated API types and mock fixtures for development and real backend for final acceptance. |

## A3. Main workflows

### New research

New session opens a structured request composed of investment budget in INR, horizon (e.g. one month), equity/fund/commodity exposure selection, objective, risk preference and optional constraints including named instrument or sector. The owner can add context in free text. Validate display-level input and then submit server request. Material ambiguity appears as backend waiting-for-input or validation status. Never transform their text into a hidden filter irreversibly.

After submission the existing chat view persists, shows run progress and opens candidate report when available. The owner can move to another session without stopping the backend. Progress panel shows named stage, counted obligations, candidates and subagent assignments, source gaps, last event and user-requested pause/resume/cancel; actions are authenticated commands via API.

### Results and comparison

The results view prioritizes user objective, as-of time, coverage and ranked candidate options. Display comparison table with comparable metrics, allocation quantities/units and fees, residual cash, alternative assets or cash, supporting reasons/risks and available forecast or scenario evidence. Mark screen-only, deep-researched, excluded, deferred and data-limited distinctions accurately. No fictitious "perfect match," fixed profit guarantee, or generic percentage confidence disconnected from returned data.

Rows and cards open versioned asset research workspaces. Include peer comparison, exclusion/near-miss rationale and provenance. Support no-eligible/no-edge as valid completed outcomes. Partial report should visibly include missing evidence and resumption route.

### Asset research workspace

Equity/ETF chart uses available OHLC and volume, with period controls, source label, adjusted/raw type and as-of. Mutual fund chart uses NAV and return history; do not invent candles for NAV. Commodity workspace distinguishes underlying reference and investable vehicle, price versus NAV and currency. Explain why candidate was selected, show business/fund metrics, comparable peers, current events, evidence sources, scenario assumptions and thesis invalidation points. User opens document/evidence references and asks follow-up in context.

### Portfolio workspace

User records actual fill type, instrument, date, shares/units, execution price/NAV, costs, amounts and optional report link. User sees validation and confirmation. Edit via proper correction/reversal contract. View date-stamped holdings, invested amount, current mark, valuation and realized/unrealized P&L; no live badge if quote is stale. Actual and planned investment values remain visually distinct. Show portfolio data gaps and refresh status, without auto-trading.

## Part B. Technical requirements

### B1. Client boundary and owned files

G0 defines actual Next.js App Router project at apps/web/. Own frontend components, routes, styles, client-side view-state, browser tests, mock fixtures specific to your lane and handoffs/web/. Generated API client, shared API schema, root lockfile, service infrastructure and canonical shared fixture are contract-owned by Codex. Request a reviewed schema/dependency change rather than manually altering generated types or inventing endpoints.

Suggested route organization:

```text
app/(workspace)/
  sessions/[sessionId]/page.tsx
  sessions/[sessionId]/runs/[runId]/page.tsx
  assets/[assetId]/page.tsx
  portfolio/page.tsx
  history/page.tsx
  settings/page.tsx
src/components/
  intake/
  chat/
  research/
  charts/
  evidence/
  portfolio/
src/api/
  generated/           # Codex/G0 managed
  client-wrapper/       # lane-owned request helper, as agreed
```

Follow actual G0 route/schemas and generated type names. Provide tested API client wrapper, error mapping, query/cache invalidation, idempotency keys for mutations and data freshness. Session identity, research IDs and tabs are URL-addressable where useful for restore, with authorized access. Keep local view preferences separate from server authority.

### B2. UI design system

Define compact design tokens for type hierarchy, spacing, neutral surface, border, focus, chart series and semantic positive/negative text indicators. Use accessible contrast, chart legends and signals that do not depend solely on color. Use consistent responsive layouts, readable visual density and coherent component states. Do not use decorative metrics or inject generic explanatory copy unrelated to the user's task. 

Desktop-first research workspace:

- Persistent left navigation with sessions and meaningful titles/status.
- Main conversation and structured intake/results.
- Context area or tabs for active asset research and evidence.
- Portfolio and methodology/settings via meaningful navigation.

For narrow viewport, preserve core reading and actions with collapsible navigation and stacked contexts. No horizontal overflow of cards; financial data tables may have deliberate scroll with accessible labels and column behavior. Use native inputs, labels, focus management and semantic headings. Respect reduced motion.

### B3. API and event-state integration

Use actual /api/v1 routes and generated type definitions from baseline. The UI must not compute authoritative financial scores, profit, allocation, candidate disposition or completion. It may format money, scale chart coordinates, sort/filter presentation with clear labels, and calculate UI-only state.

REST loads canonical resources and submits mutations. SSE event cursor persists for a run, parses actual envelope, deduplicates seq, handles reconnect/heartbeat, and repairs gaps by refetching latest snapshot when documented. Tabs reconnect independently as needed; closing browser does not cancel research. Terminal run status derives from backend. Show pause/cancel request as pending until persisted transition, and prevent redundant actions or use idempotent keys. Reject stale route/report mismatch.

Never call broker endpoints from the browser, expose secret keys, use direct model APIs, or infer fake runtime status from time elapsed. Show applicable waiting input rather than simulating percent completion. Cite verified timestamps and source/evidence IDs returned by backend.

### B4. Charts and report display

Use a lightweight, compatible chart library approved in G0, e.g. Lightweight Charts or equivalent with license checked. Derive visual series from typed backend responses. Avoid charting missing data as zero, filling gaps as trades, showing synthetic fixtures as live data, converting NAV into OHLC, or presenting forecast as actual. Label axes, units, time zone and cutoff. Support keyboard-accessible or textual equivalent for essential observations. Distinguish scenarios from forecast results, and show calculation method/assumptions where returned.

Create responsive report sections: summary/verdict; data coverage; historical performance; technical/financial or fund metrics; peer and sector comparison; events and risks; scenario/allocations; screening/selection; evidence. Defer unsupported charts until backend can supply real series, but support explicit unavailable state. Dates and rupee amounts use locale formatting while backend Decimal strings remain canonical.

### B5. Portfolio and settings

Typed forms include source-backed instrument ID and validation errors. Submit one idempotent mutation per user intent. Display backend calculations, correction history, freshness and actual date. Include navigable links to associated report and asset research. Do not store broker tokens or real holdings in browser logs/local mock files; use settings only for safe preferences and the server-authorized configuration indicator. Avoid turning data ingestion credentials into frontend text.

### B6. Offline development and browser verification

Use G0 fixture server or mock adapter with exact OpenAPI types, deterministic synthetic data and declared simulated statuses/events. Mock-only routes are for development/test and clearly separated from real production client. Do not create duplicate business logic to compensate for unavailable endpoints. A blocked backend dependency creates a documented request or placeholder with correct status, then proceed on independent pages.

Use reusable components, accessible chart and data presentations, focused tests and browser smoke. Validate browser interaction at representative desktop and narrow mobile widths, no clipping or overlapping. Test keyboard flow, errors, empty states, cancellation/resume and SSE reconnect. Screenshots of a pleasant fixture UI do not establish live integration; Codex verifies actual API in G3.

## Part C. Implementation sequence and acceptance

| Step | Output |
|---|---|
| W0 | Inspect G0 routes/types/mock fixtures and create UI planning notes |
| W1 | Responsive original shell, navigation, persistent session views and design tokens |
| W2 | Structured intake, validation and actual run control/progress/subagent cards |
| W3 | Ranked report, candidate disposition/comparison, evidence and asset tabs |
| W4 | Equities/ETF/NAV/commodity charts and sector/financial report sections |
| W5 | Follow-up chat, report revisions, portfolio ledger forms and valuation dashboard |
| W6 | Error/partial states, accessibility, browser testing, typecheck, clean build and handoff |

- WEB-01: browse new research intake, keyboard navigation and validation; valid request uses generated API.
- WEB-02: display genuine persisted run stage/counts, subordinate status and evidence summary; user can navigate while task remains active.
- WEB-03: simulate disconnect/reload and replay duplicate/gapped events; reconcile without duplicate message or fake completion.
- WEB-04: partial, blocked/input, paused/cancelled, failed, no-edge and no-eligible views retain correct actions and data.
- WEB-05: shortlist/report values, costs, residual cash, evidence and candidate status match shared fixture exactly.
- WEB-06: equity OHLC, ETF quote/NAV, mutual fund NAV and commodity reference/vehicle displayed accurately with source/as-of and gaps.
- WEB-07: open an asset, peer comparisons, evidence and follow-up from the same report version; browser back/forward restores correct view.
- WEB-08: record shared synthetic actual transaction and display backend P&L INR 70; correct stale/NAV marks and error handling.
- WEB-09: lint, typecheck, tests and production build pass; no schema drift or unauthorized API logic.
- WEB-10: real browser visual and interaction checks at desktop and narrow viewport; readable financial tables, no unwanted overflow, appropriate focus; include screenshots and test commands.

## Part D. Harness, skills and handoff

Select Gemini Helium in Antigravity's model picker; use actual free account capacity. Required tools: local filesystem/editor, terminal/Git, Node/package manager from G0, browser verification (Antigravity browser where available or local Playwright), API fixture server and screenshots. Recommended skills: accessible UI design, frontend component architecture, React/Next.js best practices, responsive visual QA, debugging and verification. Use exact discovered skill names. Optional Chrome DevTools MCP for local browser only; no external website or brokerage access. 

Do not invoke paid orchestrator/fallback or remote browser services. Do not add unnecessary UI packages without a reviewed dependency request. Deliver handoffs/web/STATUS.md, TEST-RESULTS.md, UI screenshots/artifact links, route list, actual feature-state coverage, contract requests and final local branch commit. Codex owns final browser-to-real-backend integration and approves fixes.
