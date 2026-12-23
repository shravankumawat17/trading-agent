from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse

from .contracts import (
    AssetSeries,
    CandidatePage,
    Candle,
    EntryResult,
    ErrorEnvelope,
    EventPage,
    EvidenceRef,
    MessageCreate,
    MessageResult,
    NavPoint,
    Portfolio,
    PortfolioCreate,
    PortfolioEntry,
    PortfolioValuation,
    ResearchReport,
    ResearchRequest,
    Run,
    RunCommand,
    RunEvent,
    RunStatus,
    Session,
    SessionCreate,
    SessionPage,
    Stage,
)
from .fixtures import FIXTURE_INSTRUMENTS, FixtureClock, FixtureData, FixtureModel, FixtureQuant

ERRORS = {
    400: {"model": ErrorEnvelope},
    404: {"model": ErrorEnvelope},
    409: {"model": ErrorEnvelope},
    422: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope},
}


def create_app() -> FastAPI:
    app = FastAPI(
        title="Indian Investment Research Foundation",
        version="1.0.0",
        description="G0 fixture API. All prices and reports are synthetic; no live research workflow.",
        servers=[{"url": "/"}],
    )
    clock = FixtureClock()
    data = FixtureData()
    quant = FixtureQuant()
    model = FixtureModel()
    sessions: dict[str, Session] = {}
    runs: dict[str, Run] = {}
    reports: dict[str, ResearchReport] = {}
    events: dict[str, list[RunEvent]] = {}
    portfolios: dict[str, Portfolio] = {}
    entries: dict[str, list[EntryResult]] = {}
    keys: dict[tuple[str, str], tuple[str, str]] = {}

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorEnvelope(
                code=f"HTTP_{exc.status_code}", message=str(exc.detail), request_id=str(uuid4())
            ).model_dump(mode="json"),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content=ErrorEnvelope(
                code="INVALID_REQUEST",
                message="Request did not match the contract",
                request_id=str(uuid4()),
                details={"fields": [{"path": str(e.get("loc")), "message": e.get("msg")} for e in exc.errors()]},
            ).model_dump(mode="json"),
        )

    def find_run(rid: str) -> Run:
        if rid not in runs:
            raise HTTPException(404, "Run not found")
        return runs[rid]

    def key_lookup(scope: str, key: str, body: str):
        old = keys.get((scope, key))
        if old and old[0] != body:
            raise HTTPException(409, "Idempotency key reused with different input")
        return old[1] if old else None

    def emit(rid: str, event_type: str, payload: dict):
        events[rid].append(
            RunEvent(
                run_id=rid, seq=len(events[rid]) + 1, event_type=event_type, committed_at=clock.now(), payload=payload
            )
        )

    @app.get("/health")
    def health():
        return {"status": "ok", "mode": "synthetic_fixture"}

    @app.post("/api/v1/sessions", response_model=Session, status_code=201, responses=ERRORS)
    def create_session(request: SessionCreate, idempotency_key: str = Header(alias="Idempotency-Key", min_length=1)):
        body = request.model_dump_json()
        old = key_lookup("session", idempotency_key, body)
        if old:
            return sessions[old]
        sid = str(uuid4())
        result = Session(id=sid, title=request.title, created_at=clock.now())
        sessions[sid] = result
        keys[("session", idempotency_key)] = (body, sid)
        return result

    @app.get("/api/v1/sessions", response_model=SessionPage)
    def list_sessions():
        return SessionPage(items=list(sessions.values()))

    @app.post("/api/v1/sessions/{session_id}/runs", response_model=Run, status_code=202, responses=ERRORS)
    def create_run(
        session_id: str, request: ResearchRequest, idempotency_key: str = Header(alias="Idempotency-Key", min_length=1)
    ):
        if session_id not in sessions:
            raise HTTPException(404, "Session not found")
        body = request.model_dump_json()
        scope = f"run:{session_id}"
        old = key_lookup(scope, idempotency_key, body)
        if old:
            return runs[old]
        rid = str(uuid4())
        events[rid] = []
        snapshot = data.snapshot(request)
        candidates = quant.screen(snapshot, request)
        allocation = quant.allocate(candidates, request)
        summary = model.complete("fixture")
        emit(rid, "run.admitted", {"status": "QUEUED", "stage": "ADMIT"})
        emit(rid, "screen.completed", {"count": len(candidates)})
        emit(rid, "report.fixture_published", {"version": 1, "synthetic": True})
        reports[rid] = ResearchReport(
            run_id=rid,
            version=1,
            as_of=request.as_of,
            outcome="FIXTURE",
            candidates=candidates,
            allocation=allocation,
            limitations=[summary.summary],
            synthetic=True,
        )
        result = Run(id=rid, session_id=session_id, request=request, status=RunStatus.COMPLETE, stage=Stage.PUBLISH)
        runs[rid] = result
        keys[(scope, idempotency_key)] = (body, rid)
        return result

    @app.get("/api/v1/runs/{run_id}", response_model=Run, responses=ERRORS)
    def read_run(run_id: str):
        return find_run(run_id)

    @app.get("/api/v1/runs/{run_id}/events", response_model=EventPage, responses=ERRORS)
    def read_events(run_id: str, after: int = Query(default=0, ge=0)):
        find_run(run_id)
        return EventPage(items=[e for e in events[run_id] if e.seq > after])

    @app.get("/api/v1/runs/{run_id}/stream", responses={200: {"content": {"text/event-stream": {}}}, **ERRORS})
    def stream_events(
        run_id: str,
        after: int = Query(default=0, ge=0),
        last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    ):
        find_run(run_id)
        if last_event_id is not None:
            try:
                after = max(after, int(last_event_id))
            except ValueError:
                raise HTTPException(400, "Invalid event cursor")
        return StreamingResponse(
            (
                f"id: {event.seq}\nevent: {event.event_type}\ndata: {event.model_dump_json()}\n\n"
                for event in events[run_id]
                if event.seq > after
            ),
            media_type="text/event-stream",
        )

    def unavailable_command(run_id: str, command: RunCommand):
        find_run(run_id)
        raise HTTPException(409, "G0 fixture run is terminal; durable commands belong to CORE C1")

    @app.post("/api/v1/runs/{run_id}/pause", response_model=Run, responses=ERRORS)
    def pause(run_id: str, command: RunCommand):
        return unavailable_command(run_id, command)

    @app.post("/api/v1/runs/{run_id}/resume", response_model=Run, responses=ERRORS)
    def resume(run_id: str, command: RunCommand):
        return unavailable_command(run_id, command)

    @app.post("/api/v1/runs/{run_id}/cancel", response_model=Run, responses=ERRORS)
    def cancel(run_id: str, command: RunCommand):
        return unavailable_command(run_id, command)

    @app.get("/api/v1/runs/{run_id}/candidates", response_model=CandidatePage, responses=ERRORS)
    def read_candidates(run_id: str):
        find_run(run_id)
        return CandidatePage(items=reports[run_id].candidates)

    @app.get("/api/v1/runs/{run_id}/reports/{version}", response_model=ResearchReport, responses=ERRORS)
    def read_report(run_id: str, version: int):
        find_run(run_id)
        if version != 1:
            raise HTTPException(404, "Report version not found")
        return reports[run_id]

    @app.post("/api/v1/sessions/{session_id}/messages", response_model=MessageResult, status_code=201, responses=ERRORS)
    def messages(session_id: str, request: MessageCreate):
        if session_id not in sessions:
            raise HTTPException(404, "Session not found")
        return MessageResult(id=str(uuid4()), text=request.text)

    @app.get("/api/v1/assets/{asset_id}/reports", response_model=ResearchReport, responses=ERRORS)
    def asset_report(asset_id: str, run_id: str = Query(alias="runId")):
        find_run(run_id)
        if not any(c.instrument_id == asset_id for c in reports[run_id].candidates):
            raise HTTPException(404, "Asset not part of report")
        return reports[run_id]

    @app.get("/api/v1/assets/{asset_id}/series", response_model=AssetSeries, responses=ERRORS)
    def asset_series(asset_id: str):
        prices = {ident: price for ident, price, _, _ in FIXTURE_INSTRUMENTS}
        if asset_id not in prices:
            raise HTTPException(404, "Unknown synthetic instrument")
        price = prices[asset_id]
        now = clock.now()
        if asset_id in {"MF-A", "GOLD-F"}:
            return AssetSeries(
                instrument_id=asset_id,
                as_of=now,
                series_type="nav",
                nav=[
                    NavPoint(timestamp=now - timedelta(days=offset), nav=Decimal(price - offset))
                    for offset in range(3, -1, -1)
                ],
            )
        return AssetSeries(
            instrument_id=asset_id,
            as_of=now,
            series_type="candles",
            candles=[
                Candle(
                    timestamp=now - timedelta(days=offset),
                    open=price - 1 - offset,
                    high=price + 1 - offset,
                    low=price - 2 - offset,
                    close=price - offset,
                    volume=1000,
                )
                for offset in range(3, -1, -1)
            ],
        )

    @app.get("/api/v1/evidence/{evidence_id}", response_model=EvidenceRef, responses=ERRORS)
    def evidence(evidence_id: str):
        for run in runs.values():
            for observation in data.snapshot(run.request).observations:
                if observation.evidence.evidence_id == evidence_id:
                    return observation.evidence
        raise HTTPException(404, "Fixture evidence not found")

    @app.post("/api/v1/portfolios", response_model=Portfolio, status_code=201, responses=ERRORS)
    def create_portfolio(request: PortfolioCreate):
        pid = str(uuid4())
        p = Portfolio(id=pid, title=request.title)
        portfolios[pid] = p
        entries[pid] = []
        return p

    @app.post(
        "/api/v1/portfolios/{portfolio_id}/entries", response_model=EntryResult, status_code=201, responses=ERRORS
    )
    def add_entry(
        portfolio_id: str, request: PortfolioEntry, idempotency_key: str = Header(alias="Idempotency-Key", min_length=1)
    ):
        if portfolio_id not in portfolios:
            raise HTTPException(404, "Portfolio not found")
        body = request.model_dump_json()
        scope = f"entry:{portfolio_id}"
        old = key_lookup(scope, idempotency_key, body)
        if old:
            return next(e for e in entries[portfolio_id] if e.id == old)
        result = EntryResult(id=str(uuid4()), entry=request)
        entries[portfolio_id].append(result)
        keys[(scope, idempotency_key)] = (body, result.id)
        return result

    @app.get("/api/v1/portfolios/{portfolio_id}/summary", response_model=PortfolioValuation, responses=ERRORS)
    def portfolio_summary(portfolio_id: str):
        if portfolio_id not in entries:
            raise HTTPException(404, "Portfolio not found")
        ledger = [item.entry for item in entries[portfolio_id]]
        # Fixed, documented G0 golden case; general accounting belongs to QUANT.
        if (
            len(ledger) == 1
            and ledger[0].kind == "buy"
            and ledger[0].instrument_id == "EQ-A"
            and ledger[0].quantity == 4
            and ledger[0].price_inr == 905
            and ledger[0].fees_inr == 10
        ):
            return PortfolioValuation(
                market_value_inr=3700,
                cost_basis_inr=3630,
                unrealized_pnl_inr=70,
                realized_pnl_inr=0,
                as_of=clock.now(),
                synthetic=True,
            )
        raise HTTPException(503, "General portfolio calculation reserved for QUANT")

    @app.get("/api/v1/portfolios/{portfolio_id}/timeline", response_model=list[EntryResult], responses=ERRORS)
    def timeline(portfolio_id: str):
        if portfolio_id not in entries:
            raise HTTPException(404, "Portfolio not found")
        return entries[portfolio_id]

    return app


app = create_app()
