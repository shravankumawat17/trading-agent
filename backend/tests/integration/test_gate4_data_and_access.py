"""Gate 4 tests: single-owner access boundary, fail-closed remote mode, MF live disablement, and HTTP/history edge cases."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from research_app.api import create_app
from research_app.contracts import AssetType, DataStatus, InstrumentIdentity, ResearchRequest
from research_app.fixtures import FixtureData
from research_app.ingestion.errors import ErrorCategory, ProviderError
from research_app.ingestion.http import ProviderHTTPClient
from research_app.ingestion.rights import UPSTOX_POLICY
from research_app.runtime.market_data import upstox_snapshot
from research_app.screening.engine import compute_factor_scores, hard_filter, rank_candidates


def test_gate4_access_boundary_local_token_and_remote_fail_closed(monkeypatch):
    # 1. Local loopback without APP_ACCESS_TOKEN -> allowed
    monkeypatch.delenv("APP_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("APP_DEPLOYMENT_MODE", raising=False)
    monkeypatch.delenv("RUPEELENS_DEPLOYMENT_MODE", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    c_local = TestClient(create_app(database_url=""))
    assert c_local.get("/health").json()["auth_mode"] == "owner-local-loopback"
    assert c_local.get("/api/v1/sessions").status_code == 200

    # 2. Remote deployment without APP_ACCESS_TOKEN -> fails closed (503)
    monkeypatch.setenv("APP_DEPLOYMENT_MODE", "remote")
    c_remote_no_tok = TestClient(create_app(database_url=""))
    r_fail = c_remote_no_tok.get("/api/v1/sessions")
    assert r_fail.status_code == 503
    assert r_fail.json()["code"] == "AUTH_MISCONFIGURED"
    assert c_remote_no_tok.post("/api/v1/auth/session", json={"token": "x"}).status_code == 503

    # 3. Configured APP_ACCESS_TOKEN -> unauthenticated rejected (401), Bearer/Header/Cookie accepted
    monkeypatch.setenv("APP_ACCESS_TOKEN", "owner-secret-token-123")
    c_auth = TestClient(create_app(database_url=""))
    for method, path in [
        ("GET", "/api/v1/sessions"),
        ("POST", "/api/v1/sessions"),
        ("GET", "/api/v1/runs/missing/events"),
        ("GET", "/api/v1/runs/missing/stream"),
        ("GET", "/api/v1/portfolios/missing/summary"),
        ("GET", "/api/v1/evidence/missing"),
    ]:
        res = c_auth.request(method, path)
        assert res.status_code == 401, f"{method} {path} returned {res.status_code}"
        assert res.json()["code"] == "AUTH_REQUIRED"

    # Bearer accepted
    assert c_auth.get("/api/v1/sessions", headers={"Authorization": "Bearer owner-secret-token-123"}).status_code == 200
    # X-Owner-Token accepted
    assert c_auth.get("/api/v1/sessions", headers={"X-Owner-Token": "owner-secret-token-123"}).status_code == 200
    # Cookie session flow (HTTPS for remote Secure cookie)
    c_https = TestClient(create_app(database_url=""), base_url="https://testserver")
    assert c_https.post("/api/v1/auth/session", json={"token": "wrong"}).status_code == 401
    login = c_https.post("/api/v1/auth/session", json={"token": "owner-secret-token-123"})
    assert login.status_code == 200
    assert c_https.get("/api/v1/sessions").status_code == 200
    c_https.delete("/api/v1/auth/session")
    assert c_https.get("/api/v1/sessions").status_code == 401


def test_gate4_mutual_fund_live_disabled_and_failed_history_never_ranks_high():
    now = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    req_mf = ResearchRequest(
        capital_inr=Decimal("5000.00"),
        asset_types=[AssetType.MUTUAL_FUND],
        horizon={"unit": "month", "value": 6},
        as_of=now,
    )
    dummy_adapter = SimpleNamespace()
    with pytest.raises(ValueError, match="does not support fund NAV"):
        asyncio.run(upstox_snapshot(req_mf, dummy_adapter))

    # Failed history request on one candidate must NOT crash or beat a candidate with verified history
    req_eq = ResearchRequest(
        capital_inr=Decimal("5000.00"),
        asset_types=[AssetType.EQUITY],
        horizon={"unit": "month", "value": 1},
        as_of=now,
    )
    fix = FixtureData().snapshot(req_eq)
    inst_a = InstrumentIdentity(instrument_id="EQ-A", name="Alpha", asset_type=AssetType.EQUITY, active=True)
    inst_d = InstrumentIdentity(instrument_id="EQ-D", name="Delta", asset_type=AssetType.EQUITY, active=True)
    obs_qa = fix.observations[0].model_copy(update={"instrument_id": "EQ-A", "observed_at": now, "available_at": now})
    obs_qd = fix.observations[3].model_copy(update={"instrument_id": "EQ-D", "observed_at": now, "available_at": now})
    # EQ-D has 10 rising candles (meets 1m min_bars=10); EQ-A's history request returns ERROR
    candles_d = [
        obs_qd.model_copy(
            update={
                "kind": "candle",
                "value": Decimal(100 + i * 2),
                "observed_at": now - timedelta(days=10 - i),
                "available_at": now - timedelta(days=10 - i),
                "evidence": obs_qd.evidence.model_copy(update={"evidence_id": f"ev-d-c{i}"}),
            }
        )
        for i in range(10)
    ]

    async def hist_side_effect(inst, *args):
        if inst.instrument_id == "EQ-A":
            return SimpleNamespace(status=DataStatus.ERROR, observations=[], error="timeout")
        return SimpleNamespace(status=DataStatus.OK, observations=candles_d)

    adapter = SimpleNamespace(
        instruments=AsyncMock(return_value=SimpleNamespace(status=DataStatus.OK, instruments=[inst_a, inst_d])),
        quotes=AsyncMock(return_value=SimpleNamespace(status=DataStatus.OK, observations=[obs_qa, obs_qd])),
        history=AsyncMock(side_effect=hist_side_effect),
    )
    snap = asyncio.run(upstox_snapshot(req_eq, adapter))
    filtered = hard_filter(snap, req_eq)
    scores, feats, _ = compute_factor_scores(snap, filtered, req_eq)
    ranked = rank_candidates(filtered, scores, features=feats)
    assert ranked[0].instrument_id == "EQ-D"
    assert "momentum_return" in feats["EQ-A"].missing_fields


def test_gate4_http_retries_401_429_timeout_without_leaking_token():
    attempts = {"429": 0, "401": 0, "timeout": 0}
    secret = "super-secret-upstox-token"

    async def no_sleep(_: float) -> None:
        return None

    # 1. 429 throttled -> retries and succeeds on 2nd attempt
    def handler_429(req: httpx.Request) -> httpx.Response:
        attempts["429"] += 1
        if attempts["429"] == 1:
            return httpx.Response(429, headers={"Retry-After": "1"}, text="rate limited")
        return httpx.Response(200, json={"status": "success"})

    async def run_429():
        c = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(handler_429),
            token_provider=lambda: secret,
            max_attempts=2,
            sleep=no_sleep,
        )
        try:
            res = await c.request("GET", "https://api.upstox.com/v2/market-quote/quotes")
            assert res.status_code == 200
            assert res.attempts == 2
        finally:
            await c.aclose()

    asyncio.run(run_429())

    # 2. 401 expired token -> non-retryable AUTH error, secret redacted
    def handler_401(req: httpx.Request) -> httpx.Response:
        attempts["401"] += 1
        return httpx.Response(401, text=f"Invalid token {secret}")

    async def run_401():
        c = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(handler_401),
            token_provider=lambda: secret,
            max_attempts=3,
            sleep=no_sleep,
        )
        try:
            with pytest.raises(ProviderError) as exc:
                await c.request("GET", "https://api.upstox.com/v2/market-quote/quotes")
            assert exc.value.category == ErrorCategory.AUTH
            assert exc.value.retryable is False
            assert attempts["401"] == 1
            assert secret not in str(exc.value)
        finally:
            await c.aclose()

    asyncio.run(run_401())

    # 3. Timeout -> retryable TIMEOUT error after max_attempts
    def handler_timeout(req: httpx.Request) -> httpx.Response:
        attempts["timeout"] += 1
        raise httpx.ReadTimeout("timed out")

    async def run_timeout():
        c = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(handler_timeout),
            token_provider=lambda: secret,
            max_attempts=2,
            sleep=no_sleep,
        )
        try:
            with pytest.raises(ProviderError) as exc:
                await c.request("GET", "https://api.upstox.com/v2/market-quote/quotes")
            assert exc.value.category == ErrorCategory.TIMEOUT
            assert exc.value.retryable is True
            assert attempts["timeout"] == 2
        finally:
            await c.aclose()

    asyncio.run(run_timeout())
