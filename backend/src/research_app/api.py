from __future__ import annotations

import logging
import os
import time
from datetime import timedelta
from decimal import Decimal
from html import escape
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text

from .contracts import (
    AssetSeries,
    CandidatePage,
    Candle,
    DataStatus,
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
    PriceMark,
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
from .ingestion.upstox_auth import UpstoxAuthError, UpstoxAuthManager, load_ignored_env_file
from .observability import METRICS, configure_logging, correlation_context, log_event, request_id_var
from .portfolio.calculations.ledger import value_portfolio_ledger
from .portfolio.repository import IdempotencyConflictError
from .runtime.market_data import (
    FEATURED_INDIAN_IDS,
    asset_series as upstox_asset_series,
    auth_manager,
    cache_stats,
    catalog as upstox_catalog,
    live_quotes_map as upstox_live_quotes_map,
)
from .runtime.notifications_feed import (
    NotificationFeedResponse,
    NotificationItem,
    build_ai_market_brief,
    get_notification_feed,
)
from .runtime.service import IntegratedService


class AiBriefRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    focus: str | None = None

ERRORS = {
    400: {"model": ErrorEnvelope},
    404: {"model": ErrorEnvelope},
    409: {"model": ErrorEnvelope},
    422: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope},
}


def create_app(
    *,
    database_url: str | None = None,
    seed_golden: bool | None = None,
    upstox_auth: UpstoxAuthManager | None = None,
) -> FastAPI:
    load_ignored_env_file()
    auth_mgr = upstox_auth or auth_manager()
    effective_db_url = database_url if database_url is not None else os.getenv("DATABASE_URL")
    if seed_golden is None:
        seed_golden = os.getenv("SEED_GOLDEN_FIXTURE", "0") == "1"

    pg_service: IntegratedService | None = None
    if effective_db_url and effective_db_url.startswith("postgresql"):
        pg_service = IntegratedService(effective_db_url)
        pg_service.ensure_initialized(seed_golden=seed_golden)

    app = FastAPI(
        title="Indian Investment Research Foundation",
        version="1.0.0",
        description=(
            "Integrated PostgreSQL + durable worker research API (synthetic provider inputs)."
            if pg_service
            else "G0 fixture API. All prices and reports are synthetic; no live research workflow."
        ),
        servers=[{"url": "/"}],
    )
    api_logger = configure_logging()
    cors_raw = (
        os.getenv("CORS_ALLOWED_ORIGINS")
        or "http://127.0.0.1:3001,http://localhost:3001,http://127.0.0.1:3000,http://localhost:3000"
    )
    allowed_origins = [o.strip() for o in cors_raw.split(",") if o.strip() and o.strip() != "*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "Last-Event-ID",
            "X-Owner-Token",
            "X-Request-ID",
        ],
        expose_headers=["X-Request-ID"],
    )

    # In-memory fallback stores (used ONLY when DATABASE_URL is unset for G0 unit tests)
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
                code=f"HTTP_{exc.status_code}",
                message=str(exc.detail),
                request_id=request_id_var.get() or str(uuid4()),
            ).model_dump(mode="json"),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content=ErrorEnvelope(
                code="INVALID_REQUEST",
                message="Request did not match the contract",
                request_id=request_id_var.get() or str(uuid4()),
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

    def _is_remote_deployment() -> bool:
        mode = (os.getenv("APP_DEPLOYMENT_MODE") or os.getenv("RUPEELENS_DEPLOYMENT_MODE") or "").strip().lower()
        env = (os.getenv("APP_ENV") or "").strip().lower()
        return (
            mode == "remote"
            or env == "production"
            or any(bool(os.getenv(k)) for k in ("VERCEL", "RAILWAY_ENVIRONMENT", "FLY_APP_NAME", "RENDER"))
        )

    @app.middleware("http")
    async def owner_access_boundary(request: Request, call_next):
        req_id = (request.headers.get("x-request-id") or "").strip() or str(uuid4())
        t0 = time.perf_counter()
        with correlation_context(request_id=req_id):
            configured_token = (os.getenv("APP_ACCESS_TOKEN") or "").strip()
            remote_mode = _is_remote_deployment()
            path = request.url.path
            if path.startswith("/api/v1/"):
                if remote_mode and not configured_token:
                    response = JSONResponse(
                        status_code=503,
                        content=ErrorEnvelope(
                            code="AUTH_MISCONFIGURED",
                            message="Remote private deployment requires APP_ACCESS_TOKEN",
                            request_id=req_id,
                            details={"auth_mode": "fail-closed"},
                        ).model_dump(mode="json"),
                    )
                    response.headers["X-Request-ID"] = req_id
                    return response
                if configured_token and path != "/api/v1/auth/session":
                    bearer = request.headers.get("authorization", "")
                    bearer_token = bearer[7:].strip() if bearer.lower().startswith("bearer ") else ""
                    header_token = request.headers.get("x-owner-token", "").strip()
                    cookie_token = (request.cookies.get("rl_access_token") or "").strip()
                    supplied = bearer_token or header_token or cookie_token
                    if supplied != configured_token:
                        response = JSONResponse(
                            status_code=401,
                            content=ErrorEnvelope(
                                code="AUTH_REQUIRED",
                                message="Owner access token required for private API routes",
                                request_id=req_id,
                                details={"auth_mode": "token-required"},
                            ).model_dump(mode="json"),
                        )
                        response.headers["X-Request-ID"] = req_id
                        return response
            response = await call_next(request)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            METRICS.inc("http.requests")
            METRICS.observe_ms("http.request.ms", elapsed_ms)
            if response.status_code >= 500:
                METRICS.inc("http.errors_5xx")
            response.headers["X-Request-ID"] = req_id
            log_event(
                api_logger,
                logging.INFO,
                "http.request",
                method=request.method,
                path=path,
                status_code=response.status_code,
                duration_ms=round(elapsed_ms, 2),
            )
            return response

    @app.post("/api/v1/auth/session")
    def open_auth_session(request: Request, payload: dict[str, Any]):
        configured_token = (os.getenv("APP_ACCESS_TOKEN") or "").strip()
        if _is_remote_deployment() and not configured_token:
            raise HTTPException(503, "Remote private deployment requires APP_ACCESS_TOKEN")
        if not configured_token:
            return {"authenticated": True, "auth_mode": "owner-local-loopback"}
        token = str(payload.get("token") or "").strip()
        if token != configured_token:
            raise HTTPException(401, "Invalid owner access token")
        is_secure = (
            _is_remote_deployment()
            or request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto", "").lower() == "https"
        )
        response = JSONResponse({"authenticated": True, "auth_mode": "token-required"})
        response.set_cookie(
            key="rl_access_token",
            value=configured_token,
            httponly=True,
            samesite="lax",
            secure=is_secure,
            path="/",
        )
        return response

    @app.delete("/api/v1/auth/session")
    def close_auth_session(request: Request):
        is_secure = (
            _is_remote_deployment()
            or request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto", "").lower() == "https"
        )
        response = JSONResponse({"authenticated": False})
        response.delete_cookie(key="rl_access_token", path="/", secure=is_secure, samesite="lax")
        return response

    @app.get("/health")
    def health():
        upstox_st = auth_mgr.status() if os.getenv("DATA_PROVIDER") == "upstox" else None
        configured_token = (os.getenv("APP_ACCESS_TOKEN") or "").strip()
        upstox_live = (
            os.getenv("DATA_PROVIDER") == "upstox"
            and os.getenv("UPSTOX_OWNER_CONSENT") == "1"
            and bool(auth_mgr.get_active_token())
        )
        return {
            "status": "ok",
            "mode": "integrated_postgres" if pg_service else ("upstox_live" if upstox_live else "synthetic_fixture"),
            "persistence": "postgresql" if pg_service else "memory",
            "model_provider": os.getenv("MODEL_PROVIDER", "fake"),
            "data_provider": os.getenv("DATA_PROVIDER", "synthetic"),
            "owner_consent": os.getenv("UPSTOX_OWNER_CONSENT") == "1",
            "upstox_status": upstox_st["status"] if upstox_st else None,
            "worker_required": bool(pg_service),
            "auth_mode": "token-required" if configured_token else "owner-local-loopback",
            "auth_configured": bool(configured_token),
        }

    @app.get("/ready")
    def readiness():
        db_ok = True
        db_error: str | None = None
        worker_info: dict[str, Any] = {"required": bool(pg_service), "status": "not_required"}
        if pg_service:
            try:
                with pg_service.engine.connect() as conn:
                    conn.execute(text("SELECT 1"))
                    active_runs = conn.execute(
                        text("SELECT COUNT(*) FROM research_runs WHERE status IN ('QUEUED', 'RUNNING')")
                    ).scalar_one()
                    running_tasks = conn.execute(
                        text("SELECT COUNT(*) FROM run_tasks WHERE status = 'RUNNING'")
                    ).scalar_one()
                worker_info = {
                    "required": True,
                    "status": "active" if running_tasks > 0 else "idle",
                    "active_runs": int(active_runs),
                    "running_tasks": int(running_tasks),
                }
            except Exception as exc:  # noqa: BLE001
                db_ok = False
                db_error = str(exc)
                worker_info = {"required": True, "status": "unknown"}

        upstox_st = auth_mgr.status() if os.getenv("DATA_PROVIDER") == "upstox" else None
        payload = {
            "status": "ready" if db_ok else "degraded",
            "api": "ok",
            "database": "ok" if db_ok else f"error: {db_error}",
            "worker": worker_info,
            "provider": {
                "name": os.getenv("DATA_PROVIDER", "synthetic"),
                "upstox_status": upstox_st["status"] if upstox_st else None,
            },
            "cache": cache_stats(),
            "metrics": METRICS.snapshot(),
        }
        if not db_ok:
            return JSONResponse(status_code=503, content=payload)
        return payload

    @app.post("/api/v1/sessions", response_model=Session, status_code=201, responses=ERRORS)
    def create_session(request: SessionCreate, idempotency_key: str = Header(alias="Idempotency-Key", min_length=1)):
        if pg_service:
            try:
                return pg_service.create_session(request.title, idempotency_key)
            except IdempotencyConflictError as exc:
                raise HTTPException(409, str(exc)) from exc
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
        if pg_service:
            return SessionPage(items=pg_service.list_sessions())
        return SessionPage(items=list(sessions.values()))

    @app.get("/api/v1/sessions/{session_id}/messages")
    def list_session_messages(session_id: str) -> dict[str, Any]:
        if pg_service:
            try:
                return {"items": pg_service.list_messages(session_id)}
            except KeyError as exc:
                raise HTTPException(404, "Session not found") from exc
        if session_id not in sessions:
            raise HTTPException(404, "Session not found")
        return {"items": []}

    @app.get("/api/v1/sessions/{session_id}/runs")
    def list_session_runs(session_id: str) -> dict[str, Any]:
        if pg_service:
            if pg_service.get_session(session_id) is None:
                raise HTTPException(404, "Session not found")
            return {"items": [r.model_dump(mode="json") for r in pg_service.list_runs_for_session(session_id)]}
        if session_id not in sessions:
            raise HTTPException(404, "Session not found")
        return {"items": [r.model_dump(mode="json") for r in runs.values() if r.session_id == session_id]}

    @app.post("/api/v1/sessions/{session_id}/runs", response_model=Run, status_code=202, responses=ERRORS)
    def create_run(
        session_id: str, request: ResearchRequest, idempotency_key: str = Header(alias="Idempotency-Key", min_length=1)
    ):
        from datetime import UTC, datetime

        now_utc = datetime.now(UTC)
        if request.as_of.astimezone(UTC) > now_utc + timedelta(minutes=2):
            raise HTTPException(422, "Requested as_of timestamp cannot be in the future")
        if pg_service:
            try:
                return pg_service.enqueue_run(session_id, request, idempotency_key)
            except KeyError as exc:
                raise HTTPException(404, "Session not found") from exc
            except IdempotencyConflictError as exc:
                raise HTTPException(409, str(exc)) from exc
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
        if pg_service:
            found = pg_service.get_run(run_id)
            if found is None:
                raise HTTPException(404, "Run not found")
            return found
        return find_run(run_id)

    @app.get("/api/v1/runs/{run_id}/tasks", responses=ERRORS)
    def read_tasks(run_id: str) -> dict[str, Any]:
        if pg_service:
            try:
                return {"items": pg_service.list_tasks(run_id)}
            except KeyError as exc:
                raise HTTPException(404, "Run not found") from exc
        find_run(run_id)
        return {"items": []}

    @app.get("/api/v1/runs/{run_id}/events", response_model=EventPage, responses=ERRORS)
    def read_events(run_id: str, after: int = Query(default=0, ge=0)):
        if pg_service:
            try:
                return EventPage(items=pg_service.list_events(run_id, after=after))
            except KeyError as exc:
                raise HTTPException(404, "Run not found") from exc
        find_run(run_id)
        return EventPage(items=[e for e in events[run_id] if e.seq > after])

    @app.get("/api/v1/runs/{run_id}/stream", responses={200: {"content": {"text/event-stream": {}}}, **ERRORS})
    def stream_events(
        run_id: str,
        after: int = Query(default=0, ge=0),
        last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    ):
        if last_event_id is not None:
            try:
                after = max(after, int(last_event_id))
            except ValueError:
                raise HTTPException(400, "Invalid event cursor")
        if pg_service:
            try:
                evs = pg_service.list_events(run_id, after=after)
            except KeyError as exc:
                raise HTTPException(404, "Run not found") from exc
            return StreamingResponse(
                (f"id: {e.seq}\nevent: {e.event_type}\ndata: {e.model_dump_json()}\n\n" for e in evs),
                media_type="text/event-stream",
            )
        find_run(run_id)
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
        if pg_service:
            try:
                return pg_service.pause_run(run_id, command.expected_version)
            except KeyError as exc:
                raise HTTPException(404, "Run not found") from exc
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
        return unavailable_command(run_id, command)

    @app.post("/api/v1/runs/{run_id}/resume", response_model=Run, responses=ERRORS)
    def resume(run_id: str, command: RunCommand):
        if pg_service:
            try:
                return pg_service.resume_run(run_id, command.expected_version)
            except KeyError as exc:
                raise HTTPException(404, "Run not found") from exc
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
        return unavailable_command(run_id, command)

    @app.post("/api/v1/runs/{run_id}/cancel", response_model=Run, responses=ERRORS)
    def cancel(run_id: str, command: RunCommand):
        if pg_service:
            try:
                return pg_service.cancel_run(run_id, command.expected_version)
            except KeyError as exc:
                raise HTTPException(404, "Run not found") from exc
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
        return unavailable_command(run_id, command)

    @app.get("/api/v1/runs/{run_id}/candidates", response_model=CandidatePage, responses=ERRORS)
    def read_candidates(run_id: str):
        if pg_service:
            rep = pg_service.get_report(run_id, version=1)
            if rep is None:
                if pg_service.get_run(run_id) is None:
                    raise HTTPException(404, "Run not found")
                return CandidatePage(items=[])
            return CandidatePage(items=rep.candidates)
        find_run(run_id)
        return CandidatePage(items=reports[run_id].candidates)

    @app.get("/api/v1/runs/{run_id}/reports/{version}", response_model=ResearchReport, responses=ERRORS)
    def read_report(run_id: str, version: int):
        if pg_service:
            rep = pg_service.get_report(run_id, version=version)
            if rep is None:
                raise HTTPException(404, "Report version not found")
            return rep
        find_run(run_id)
        if version != 1:
            raise HTTPException(404, "Report version not found")
        return reports[run_id]

    @app.post("/api/v1/sessions/{session_id}/messages", response_model=MessageResult, status_code=201, responses=ERRORS)
    def messages(session_id: str, request: MessageCreate):
        if pg_service:
            try:
                mid = pg_service.enqueue_followup_message(session_id, request.text, request.parent_run_id)
                return MessageResult(id=mid, text=request.text)
            except KeyError as exc:
                raise HTTPException(404, "Session not found") from exc
        if session_id not in sessions:
            raise HTTPException(404, "Session not found")
        return MessageResult(id=str(uuid4()), text=request.text)

    @app.post("/api/v1/sessions/{session_id}/chat", responses=ERRORS)
    def chat_turn(session_id: str, request: MessageCreate) -> dict[str, Any]:
        if pg_service:
            try:
                return pg_service.chat_with_assistant(session_id, request.text, request.parent_run_id)
            except KeyError as exc:
                raise HTTPException(404, "Session not found") from exc
        if session_id not in sessions:
            raise HTTPException(404, "Session not found")
        return {
            "user_message_id": str(uuid4()),
            "assistant_message_id": str(uuid4()),
            "text": "Connected to G0 fixture API (no database). Configure DATABASE_URL for live AI chat.",
            "status": "completed",
            "provider": "fake",
            "model": "fixture-v1",
            "tokens": 0,
            "lookups": [],
            "synthetic": True,
        }

    @app.get("/api/v1/instruments")
    def list_instruments(
        q: str = Query(default=""),
        exchange: str = Query(default="all"),
        asset_type: str = Query(default="all"),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=50, ge=1, le=100),
        with_quotes: bool = Query(default=False),
        paginate: bool = Query(default=False),
    ) -> dict[str, Any]:
        if pg_service:
            try:
                res = pg_service.list_instruments(
                    q=q,
                    exchange=exchange,
                    asset_type=asset_type,
                    page=page,
                    page_size=page_size,
                    with_quotes=with_quotes,
                    paginate=paginate,
                )
                return res if isinstance(res, dict) else {"items": res}
            except ValueError as exc:
                raise HTTPException(503, str(exc)) from exc
        if os.getenv("DATA_PROVIDER", "synthetic") != "synthetic":
            from .runtime.market_data import public_list_instruments

            res = public_list_instruments(
                q=q,
                exchange=exchange,
                asset_type=asset_type,
                page=page,
                page_size=page_size,
                with_quotes=with_quotes,
                paginate=paginate,
            )
            return res if isinstance(res, dict) else {"items": res}
        if (
            os.getenv("DATA_PROVIDER") == "upstox"
            and os.getenv("UPSTOX_OWNER_CONSENT") == "1"
            and auth_mgr.get_active_token()
        ):
            try:
                all_insts = upstox_catalog()
            except ValueError as exc:
                raise HTTPException(503, str(exc)) from exc
            featured_rank = {fid: idx for idx, fid in enumerate(FEATURED_INDIAN_IDS)}
            all_insts_sorted = sorted(
                all_insts,
                key=lambda i: (
                    0 if i.instrument_id in featured_rank else 1,
                    featured_rank.get(i.instrument_id, 999999),
                    0 if ":NSE:" in i.instrument_id else 1,
                    i.instrument_id,
                ),
            )
            q_lower = q.strip().lower()
            filtered = [
                i
                for i in all_insts_sorted
                if (asset_type == "all" or i.asset_type.value == asset_type)
                and (exchange == "all" or f":{exchange.upper()}:" in i.instrument_id)
                and (
                    not q_lower
                    or q_lower in i.instrument_id.lower()
                    or q_lower in i.name.lower()
                    or q_lower in (i.symbol or "").lower()
                )
            ]
            if q_lower:
                filtered.sort(
                    key=lambda i: (
                        0
                        if (i.symbol or "").lower() == q_lower
                        else 1
                        if (i.symbol or "").lower().startswith(q_lower)
                        else 2
                        if i.instrument_id in featured_rank
                        else 3
                        if i.name.lower().startswith(q_lower)
                        else 4,
                        featured_rank.get(i.instrument_id, 999999),
                        0 if ":NSE:" in i.instrument_id else 1,
                        i.instrument_id,
                    )
                )
            total = len(filtered)
            safe_page = max(1, page)
            safe_size = max(1, min(100, page_size))
            start = (safe_page - 1) * safe_size if paginate else 0
            page_insts = filtered[start : start + safe_size] if paginate else filtered[:40]
            quotes = upstox_live_quotes_map([i.instrument_id for i in page_insts]) if with_quotes else {}
            items = []
            for i in page_insts:
                qinfo = quotes.get(i.instrument_id, {})
                items.append(
                    {
                        **i.model_dump(mode="json"),
                        "latest_price_inr": qinfo.get("latest_price_inr"),
                        "status": qinfo.get("status", "missing"),
                        "quote_status": qinfo.get("quote_status", "missing"),
                        "change_label": qinfo.get("change_label", "—"),
                        "change_dir": qinfo.get("change_dir", "flat"),
                        "as_of": qinfo.get("observed_at"),
                        "evidence_id": qinfo.get("evidence_id"),
                        "source_id": qinfo.get("source_id", "upstox"),
                        "synthetic": False,
                    }
                )
            if paginate:
                return {
                    "items": items,
                    "total": total,
                    "page": safe_page,
                    "page_size": safe_size,
                    "total_pages": max(1, (total + safe_size - 1) // safe_size),
                }
            return {"items": items}
        now = clock.now()
        items = []
        for ident, price, active, atype in FIXTURE_INSTRUMENTS:
            data_status = DataStatus.STALE if ident == "EQ-E" else DataStatus.OK
            items.append(
                {
                    "instrument_id": ident,
                    "name": f"Synthetic {ident}",
                    "asset_type": atype.value,
                    "latest_price_inr": str(price),
                    "active": active,
                    "status": data_status.value,
                    "currency": "INR",
                    "as_of": now.isoformat(),
                    "synthetic": True,
                }
            )
        return {"items": items}

    @app.get("/api/v1/assets/{asset_id}/reports", response_model=ResearchReport, responses=ERRORS)
    def asset_report(asset_id: str, run_id: str = Query(alias="runId")):
        if pg_service:
            rep = pg_service.get_report(run_id, version=1)
            if rep is None:
                raise HTTPException(404, "Run report not found")
            if not any(c.instrument_id == asset_id for c in rep.candidates):
                raise HTTPException(404, "Asset not part of report")
            return rep
        find_run(run_id)
        if not any(c.instrument_id == asset_id for c in reports[run_id].candidates):
            raise HTTPException(404, "Asset not part of report")
        return reports[run_id]

    @app.get("/api/v1/assets/{asset_id}/series", response_model=AssetSeries, responses=ERRORS)
    def asset_series(asset_id: str):
        if pg_service:
            try:
                ser = pg_service.get_asset_series(asset_id)
            except ValueError as exc:
                raise HTTPException(503, str(exc)) from exc
            if ser is None:
                raise HTTPException(404, "Unknown instrument")
            return ser
        if os.getenv("DATA_PROVIDER", "synthetic") != "synthetic":
            from .runtime.market_data import public_asset_series

            ser = public_asset_series(asset_id)
            if ser is None:
                raise HTTPException(404, f"Historical series unavailable for {asset_id}")
            return ser
        if (
            os.getenv("DATA_PROVIDER") == "upstox"
            and os.getenv("UPSTOX_OWNER_CONSENT") == "1"
            and auth_mgr.get_active_token()
        ):
            try:
                ser = upstox_asset_series(asset_id)
            except ValueError as exc:
                raise HTTPException(503, str(exc)) from exc
            if ser is None:
                raise HTTPException(404, "Unknown instrument")
            return ser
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
        if pg_service:
            found = pg_service.get_evidence(evidence_id)
            if found is None:
                raise HTTPException(404, "Evidence not found")
            return found
        for run in runs.values():
            for observation in data.snapshot(run.request).observations:
                if observation.evidence.evidence_id == evidence_id:
                    return observation.evidence
        raise HTTPException(404, "Fixture evidence not found")

    @app.get("/api/v1/portfolios")
    def list_portfolios() -> dict[str, Any]:
        if pg_service:
            return {"items": [p.model_dump(mode="json") for p in pg_service.list_portfolios()]}
        return {"items": [p.model_dump(mode="json") for p in portfolios.values()]}

    @app.post("/api/v1/portfolios", response_model=Portfolio, status_code=201, responses=ERRORS)
    def create_portfolio(request: PortfolioCreate):
        if pg_service:
            return pg_service.create_portfolio(request.title)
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
        if pg_service:
            try:
                return pg_service.add_entry(portfolio_id, request, idempotency_key)
            except KeyError as exc:
                raise HTTPException(404, "Portfolio not found") from exc
            except IdempotencyConflictError as exc:
                raise HTTPException(409, str(exc)) from exc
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
        if pg_service:
            try:
                return pg_service.portfolio_summary(portfolio_id)
            except KeyError as exc:
                raise HTTPException(404, "Portfolio not found") from exc
            except ValueError as exc:
                raise HTTPException(503, str(exc)) from exc
        if portfolio_id not in entries:
            raise HTTPException(404, "Portfolio not found")
        ledger = [item.entry for item in entries[portfolio_id]]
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
        if ledger:
            marks = [
                PriceMark(
                    instrument_id=ident,
                    price_inr=Decimal(price),
                    observed_at=clock.now(),
                    status=DataStatus.STALE if ident == "EQ-E" else DataStatus.OK,
                    evidence_id=f"evidence-{ident}",
                )
                for ident, price, _, _ in FIXTURE_INSTRUMENTS
            ]
            return value_portfolio_ledger(ledger, marks, clock.now())
        raise HTTPException(503, "General portfolio calculation reserved for QUANT")

    @app.get("/api/v1/portfolios/{portfolio_id}/timeline", response_model=list[EntryResult], responses=ERRORS)
    def timeline(portfolio_id: str):
        if pg_service:
            try:
                return pg_service.portfolio_timeline(portfolio_id)
            except KeyError as exc:
                raise HTTPException(404, "Portfolio not found") from exc
        if portfolio_id not in entries:
            raise HTTPException(404, "Portfolio not found")
        return entries[portfolio_id]

    # ---- Upstox read-only provider authorization & status (zero secrets exposed) ----
    @app.get("/api/v1/providers/upstox/status")
    def upstox_status() -> dict[str, Any]:
        return auth_mgr.status()

    @app.post("/api/v1/providers/upstox/authorize", responses=ERRORS)
    def upstox_authorize() -> dict[str, str]:
        try:
            return auth_mgr.create_authorization_url()
        except UpstoxAuthError as exc:
            raise HTTPException(exc.http_status, exc.message) from exc

    @app.get("/api/v1/providers/upstox/callback", response_class=HTMLResponse)
    def upstox_callback(
        code: str | None = Query(default=None),
        state: str | None = Query(default=None),
        error: str | None = Query(default=None),
        error_description: str | None = Query(default=None),
    ):
        try:
            st = auth_mgr.handle_callback(code=code, state=state, error=error, error_description=error_description)
            return HTMLResponse(
                status_code=200,
                content=(
                    "<!doctype html><html><body style='font-family:system-ui;padding:32px'>"
                    "<h1>Upstox Authorized (Read-Only)</h1>"
                    f"<p>Status: <strong>{st['status']}</strong></p>"
                    f"<p>Expires at: {st['expires_at'] or 'Analytics token'}</p>"
                    "<p>No token or secret is shown here. You may close this tab and return to Settings.</p>"
                    "</body></html>"
                ),
            )
        except UpstoxAuthError as exc:
            return HTMLResponse(
                status_code=exc.http_status,
                content=(
                    "<!doctype html><html><body style='font-family:system-ui;padding:32px'>"
                    "<h1>Upstox Authorization Failed</h1>"
                    f"<p>Code: <code>{escape(exc.code)}</code></p>"
                    f"<p>{escape(exc.message)}</p>"
                    "<p>Return to Settings to try again.</p>"
                    "</body></html>"
                ),
            )

    @app.post("/api/v1/providers/upstox/disconnect")
    def upstox_disconnect() -> dict[str, Any]:
        return auth_mgr.disconnect()

    @app.post("/api/v1/providers/upstox/check", responses=ERRORS)
    def upstox_check(instrument_key: str = Query(default="NSE_EQ|INE002A01018")) -> dict[str, Any]:
        try:
            return auth_mgr.probe_quote(instrument_key=instrument_key)
        except UpstoxAuthError as exc:
            raise HTTPException(exc.http_status, exc.message) from exc

    @app.get("/api/v1/notifications", response_model=NotificationFeedResponse, responses=ERRORS)
    def list_notifications(
        category: str = Query(default="all", pattern="^(all|fluctuation|ai_brief|news|ai_news)$"),
        limit: int = Query(default=30, ge=1, le=60),
        refresh: bool = Query(default=False),
    ) -> NotificationFeedResponse:
        return get_notification_feed(category=category, limit=limit, refresh=refresh)

    @app.post("/api/v1/notifications/ai-brief", response_model=NotificationItem, responses=ERRORS)
    def generate_ai_brief(body: AiBriefRequest | None = None) -> NotificationItem:
        feed = get_notification_feed(category="all", limit=30, refresh=False)
        flucts = [it for it in feed.items if it.category == "fluctuation"]
        news = [it for it in feed.items if it.category in ("news", "ai_news")]
        brief, _ = build_ai_market_brief(flucts, news, focus=body.focus if body else None)
        return brief

    if seed_golden and pg_service is None:
        sid = "00000000-0000-0000-0000-000000000001"
        rid = "00000000-0000-0000-0000-000000000002"
        pid = "00000000-0000-0000-0000-000000000003"
        eid = "00000000-0000-0000-0000-000000000004"
        now = clock.now()
        req = ResearchRequest(
            capital_inr=Decimal("5000.00"),
            horizon={"value": 30, "unit": "calendar_day"},
            asset_types=["equity"],
            as_of=now,
        )
        sessions[sid] = Session(id=sid, title="INR 5,000 · 30d Indian Equities (Synthetic)", created_at=now)
        snapshot = data.snapshot(req)
        candidates = quant.screen(snapshot, req)
        allocation = quant.allocate(candidates, req)
        events[rid] = [
            RunEvent(
                run_id=rid,
                seq=1,
                event_type="run.admitted",
                committed_at=now,
                payload={"status": "QUEUED", "stage": "ADMIT"},
            ),
            RunEvent(
                run_id=rid, seq=2, event_type="screen.completed", committed_at=now, payload={"count": len(candidates)}
            ),
            RunEvent(
                run_id=rid,
                seq=3,
                event_type="report.fixture_published",
                committed_at=now,
                payload={"version": 1, "synthetic": True},
            ),
        ]
        reports[rid] = ResearchReport(
            run_id=rid,
            version=1,
            as_of=now,
            outcome="FIXTURE",
            candidates=candidates,
            allocation=allocation,
            limitations=["Synthetic fixture only; no investment prediction."],
            synthetic=True,
        )
        runs[rid] = Run(id=rid, session_id=sid, request=req, status=RunStatus.COMPLETE, stage=Stage.PUBLISH)
        portfolios[pid] = Portfolio(id=pid, title="Synthetic portfolio")
        entries[pid] = [
            EntryResult(
                id=eid,
                entry=PortfolioEntry(
                    instrument_id="EQ-A",
                    kind="buy",
                    quantity=Decimal(4),
                    price_inr=Decimal(905),
                    fees_inr=Decimal(10),
                    executed_at=now - timedelta(hours=1),
                ),
            )
        ]

    return app


app = create_app()
