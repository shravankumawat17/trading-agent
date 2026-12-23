"use client";

import type {
  AssetSeries,
  EntryResult,
  EvidenceRef,
  MessageResult,
  Portfolio,
  PortfolioEntry,
  PortfolioValuation,
  ResearchReport,
  ResearchRequest,
  Run,
  RunEvent,
  Session,
} from "@/api/client-wrapper/types";
import {
  DEMO_AS_OF,
  DEMO_ENTRY_ID,
  DEMO_EVIDENCE,
  DEMO_GOLDEN_VALUATION,
  DEMO_PORTFOLIO,
  DEMO_PORTFOLIO_ID,
  DEMO_RUN_ID,
  DEMO_SEEDED_EVENTS,
  DEMO_SEEDED_REPORT,
  DEMO_SEEDED_RUN,
  DEMO_SEEDED_SESSION,
  DEMO_SERIES,
} from "./demo-fixtures";

export interface DemoChatMessage {
  id: string;
  sessionId: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  runId?: string;
  evidenceIds?: string[];
  synthetic?: boolean;
}

interface DemoState {
  sessions: Session[];
  runs: Record<string, Run>;
  reports: Record<string, ResearchReport>;
  events: Record<string, RunEvent[]>;
  messages: Record<string, DemoChatMessage[]>;
  entries: EntryResult[];
}

const STORAGE_KEY = "ira-demo-state-v1";

function buildInitialState(): DemoState {
  return {
    sessions: [DEMO_SEEDED_SESSION],
    runs: { [DEMO_RUN_ID]: DEMO_SEEDED_RUN },
    reports: { [`${DEMO_RUN_ID}:1`]: DEMO_SEEDED_REPORT },
    events: { [DEMO_RUN_ID]: [...DEMO_SEEDED_EVENTS] },
    messages: {
      [DEMO_SESSION_ID]: [
        {
          id: "msg-seed-user-1",
          sessionId: DEMO_SESSION_ID,
          role: "user",
          content: "Evaluate INR 5,000 for 30 calendar days across Indian cash equities with moderate risk.",
          createdAt: DEMO_AS_OF,
          synthetic: true,
        },
        {
          id: "msg-seed-asst-1",
          sessionId: DEMO_SESSION_ID,
          role: "assistant",
          content:
            "Synthetic fixture run complete for INR 5,000.00 over 30 calendar days. Two equities passed hard filters (EQ-A at INR 900.00, EQ-D at INR 1,200.00), two were excluded (EQ-B exceeds budget, EQ-C inactive), and one is data-limited (EQ-E stale quote). Example fixture allocation: EQ-A x 4 + EQ-D x 1 = INR 4,820.00 including synthetic fees, leaving INR 180.00 cash.",
          createdAt: DEMO_AS_OF,
          runId: DEMO_RUN_ID,
          evidenceIds: ["evidence-EQ-A", "evidence-EQ-D", "evidence-EQ-E"],
          synthetic: true,
        },
      ],
    },
    entries: [
      {
        id: DEMO_ENTRY_ID,
        entry: {
          instrument_id: "EQ-A",
          kind: "buy",
          quantity: "4",
          price_inr: "905",
          fees_inr: "10",
          executed_at: "2026-12-21T09:00:00Z",
          original_entry_id: null,
          report_id: null,
        },
      },
    ],
  };
}

const DEMO_SESSION_ID = DEMO_SEEDED_SESSION.id;

function loadState(): DemoState {
  if (typeof window === "undefined") return buildInitialState();
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return buildInitialState();
    const parsed = JSON.parse(raw) as DemoState;
    if (!Array.isArray(parsed.sessions) || !parsed.runs || !parsed.reports) {
      return buildInitialState();
    }
    return parsed;
  } catch {
    return buildInitialState();
  }
}

function saveState(state: DemoState) {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore storage quota errors in restricted browsing contexts
  }
}

export function resetDemoState(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(STORAGE_KEY);
}

export const demoAdapter = {
  listSessions(): Session[] {
    return loadState().sessions;
  },

  getSession(sessionId: string): Session | null {
    return loadState().sessions.find((s) => s.id === sessionId) ?? null;
  },

  listSessionRuns(sessionId: string): Run[] {
    const st = loadState();
    return Object.values(st.runs).filter((r) => r.session_id === sessionId);
  },

  getMessages(sessionId: string): DemoChatMessage[] {
    return loadState().messages[sessionId] ?? [];
  },

  createSession(title: string): Session {
    const st = loadState();
    const id = `demo-sess-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    const session: Session = { id, title: title.trim() || "Untitled research", created_at: new Date().toISOString() };
    st.sessions = [session, ...st.sessions];
    st.messages[id] = [];
    saveState(st);
    return session;
  },

  createRun(sessionId: string, request: ResearchRequest): Run {
    const st = loadState();
    const id = `demo-run-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    const now = new Date().toISOString();
    const run: Run = {
      id,
      session_id: sessionId,
      stage: "PUBLISH",
      status: "COMPLETE",
      synthetic: true,
      version: 1,
      request: {
        ...request,
        capital_inr: String(request.capital_inr),
        allow_cash: request.allow_cash ?? true,
        excluded_instruments: request.excluded_instruments ?? [],
        instructions: request.instructions ?? "",
        instrument_ids: request.instrument_ids ?? [],
        max_loss_inr: request.max_loss_inr != null ? String(request.max_loss_inr) : null,
        maximum_positions: request.maximum_positions ?? 3,
        objective: request.objective ?? "risk_adjusted_opportunity",
        parent_run_id: request.parent_run_id ?? null,
        risk: request.risk ?? "moderate",
        sectors: request.sectors ?? [],
        budget: request.budget
          ? { ...request.budget, paid_inr: "0.00" }
          : {
              max_model_calls: 40,
              max_model_tokens: 48000,
              max_provider_calls: 250,
              paid_inr: "0.00",
              wall_limit_seconds: 3600,
            },
      },
    };
    const report: ResearchReport = {
      ...DEMO_SEEDED_REPORT,
      run_id: id,
      as_of: now,
      limitations: [
        "Synthetic deterministic demo mode only; no live market data or investment prediction.",
        "Allocation mirrors the canonical G0 INR 5,000 fixture rather than browser-computed math.",
      ],
    };
    st.runs[id] = run;
    st.reports[`${id}:1`] = report;
    st.events[id] = [
      { run_id: id, seq: 1, event_type: "run.admitted", committed_at: now, payload: { stage: "ADMIT", status: "QUEUED" } },
      { run_id: id, seq: 2, event_type: "screen.completed", committed_at: now, payload: { count: 5 } },
      { run_id: id, seq: 3, event_type: "report.fixture_published", committed_at: now, payload: { version: 1, synthetic: true } },
    ];
    const msgs = st.messages[sessionId] ?? [];
    msgs.push(
      {
        id: `msg-u-${Date.now()}`,
        sessionId,
        role: "user",
        content:
          request.instructions?.trim() ||
          `Research request: INR ${request.capital_inr} · ${request.horizon.value} ${request.horizon.unit} · ${request.asset_types.join(", ")} (${request.risk ?? "moderate"} risk).`,
        createdAt: now,
        synthetic: true,
      },
      {
        id: `msg-a-${Date.now() + 1}`,
        sessionId,
        role: "assistant",
        content:
          "Completed deterministic demo replay using canonical G0 fixtures. Open the Run Report to inspect candidate dispositions, allocation (INR 4,820.00 / INR 180.00 cash left), and evidence digests.",
        createdAt: now,
        runId: id,
        evidenceIds: ["evidence-EQ-A", "evidence-EQ-D"],
        synthetic: true,
      },
    );
    st.messages[sessionId] = msgs;
    saveState(st);
    return run;
  },

  getRun(runId: string): Run | null {
    return loadState().runs[runId] ?? null;
  },

  getReport(runId: string, version = 1): ResearchReport | null {
    return loadState().reports[`${runId}:${version}`] ?? null;
  },

  getEvents(runId: string): RunEvent[] {
    return loadState().events[runId] ?? [];
  },

  transitionRunStatus(runId: string, nextStatus: Run["status"], eventType: string): Run | null {
    const st = loadState();
    const run = st.runs[runId];
    if (!run) return null;
    run.status = nextStatus;
    const evs = st.events[runId] ?? [];
    const nextSeq = evs.length > 0 ? Math.max(...evs.map((e) => e.seq)) + 1 : 1;
    evs.push({
      run_id: runId,
      seq: nextSeq,
      event_type: eventType,
      committed_at: new Date().toISOString(),
      payload: { status: nextStatus, synthetic_replay: true },
    });
    st.events[runId] = evs;
    saveState(st);
    return { ...run };
  },

  postMessage(sessionId: string, content: string): MessageResult {
    const st = loadState();
    const now = new Date().toISOString();
    const id = `msg-${Date.now()}`;
    const msgs = st.messages[sessionId] ?? [];
    msgs.push(
      { id, sessionId, role: "user", content, createdAt: now, synthetic: true },
      {
        id: `${id}-reply`,
        sessionId,
        role: "assistant",
        content:
          "Demo response (backend disconnected): Follow-up recorded locally. In integrated mode, this invokes the durable research gateway with your pinned report revision and returns evidence-backed reasoning.",
        createdAt: now,
        evidenceIds: ["evidence-EQ-A"],
        synthetic: true,
      },
    );
    st.messages[sessionId] = msgs;
    saveState(st);
    return { id, status: "recorded", text: content };
  },

  getSeries(assetId: string): AssetSeries | null {
    return DEMO_SERIES[assetId] ?? null;
  },

  getEvidence(evidenceId: string): EvidenceRef | null {
    return DEMO_EVIDENCE[evidenceId] ?? null;
  },

  getPortfolio(): Portfolio {
    return DEMO_PORTFOLIO;
  },

  getEntries(): EntryResult[] {
    return loadState().entries;
  },

  addEntry(entry: PortfolioEntry): EntryResult {
    const st = loadState();
    const result: EntryResult = {
      id: `demo-entry-${Date.now()}`,
      entry: {
        instrument_id: entry.instrument_id,
        kind: entry.kind,
        quantity: entry.quantity != null ? String(entry.quantity) : null,
        price_inr: String(entry.price_inr),
        fees_inr: String(entry.fees_inr ?? "0"),
        executed_at: entry.executed_at,
        original_entry_id: entry.original_entry_id ?? null,
        report_id: entry.report_id ?? null,
      },
    };
    st.entries = [result, ...st.entries];
    saveState(st);
    return result;
  },

  getPortfolioValuation(): { valuation: PortfolioValuation | null; note?: string } {
    const entries = loadState().entries;
    const isGoldenOnly =
      entries.length === 1 &&
      entries[0].entry.instrument_id === "EQ-A" &&
      entries[0].entry.quantity === "4" &&
      entries[0].entry.price_inr === "905" &&
      entries[0].entry.fees_inr === "10";
    if (isGoldenOnly) {
      return { valuation: DEMO_GOLDEN_VALUATION };
    }
    return {
      valuation: null,
      note: "General portfolio valuation is deferred to QUANT integration (HTTP 503 in G0 baseline). Browser intentionally does not calculate P&L.",
    };
  },

  demoPortfolioId: DEMO_PORTFOLIO_ID,
};
