"""Focused mocked tests for server-side Upstox OAuth, Analytics Token, read-only probe, and secret hygiene."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from research_app.api import create_app
from research_app.ingestion.upstox_auth import (
    UpstoxAuthError,
    UpstoxAuthManager,
    load_ignored_env_file,
    next_upstox_expiry_ist,
)

FAKE_KEY = "FAKE-UPSTOX-API-KEY-1234"
FAKE_SECRET = "FAKE-UPSTOX-SECRET-MUST-NOT-LEAK-9876"
FAKE_TOKEN = "FAKE-UPSTOX-ACCESS-TOKEN-XYZ-5555"


def _make_mgr(handler=None, *, now: datetime | None = None, api_key=FAKE_KEY, api_secret=FAKE_SECRET, analytics=""):
    current = now or datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    transport = httpx.MockTransport(handler) if handler else None
    return UpstoxAuthManager(
        api_key=api_key,
        api_secret=api_secret,
        analytics_token=analytics,
        clock=lambda: current,
        transport=transport,
    )


def test_next_upstox_expiry_ist_rule():
    # 2026-12-23 15:30 IST (10:00 UTC) -> expires 2026-12-24 03:30 IST (2026-12-23 22:00 UTC)
    now = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    exp = next_upstox_expiry_ist(now)
    assert exp == datetime(2026, 12, 23, 22, 0, tzinfo=UTC)

    # 2026-12-23 02:00 IST (2026-12-22 20:30 UTC) -> expires same morning 03:30 IST (2026-12-22 22:00 UTC)
    early = datetime(2026, 12, 22, 20, 30, tzinfo=UTC)
    assert next_upstox_expiry_ist(early) == datetime(2026, 12, 22, 22, 0, tzinfo=UTC)


def test_missing_credentials_and_analytics_token_status():
    missing = _make_mgr(api_key="", api_secret="")
    st = missing.status()
    assert st["status"] == "missing_credentials"
    assert st["configured"] is False
    with pytest.raises(UpstoxAuthError) as exc:
        missing.create_authorization_url()
    assert exc.value.code == "missing_credentials"

    analytics = _make_mgr(api_key="", api_secret="", analytics=FAKE_TOKEN)
    st2 = analytics.status()
    assert st2["status"] == "connected"
    assert st2["auth_method"] == "analytics_token"
    assert FAKE_TOKEN not in str(st2)


def test_oauth_success_csrf_denied_and_zero_secret_exposure(tmp_path: Path):
    def token_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/login/authorization/token"
        assert "application/x-www-form-urlencoded" in request.headers.get("content-type", "")
        return httpx.Response(200, json={"access_token": FAKE_TOKEN})

    store = tmp_path / "upstox_token.json"
    now = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    mgr = UpstoxAuthManager(
        api_key=FAKE_KEY,
        api_secret=FAKE_SECRET,
        analytics_token="",
        token_store_path=store,
        clock=lambda: now,
        transport=httpx.MockTransport(token_handler),
    )
    app = create_app(upstox_auth=mgr)
    client = TestClient(app)

    # Authorize URL contains NO secret
    auth_res = client.post("/api/v1/providers/upstox/authorize")
    assert auth_res.status_code == 200
    auth_url = auth_res.json()["authorize_url"]
    assert FAKE_SECRET not in auth_url
    state = parse_qs(urlparse(auth_url).query)["state"][0]

    # Invalid CSRF state rejected
    bad_state = client.get("/api/v1/providers/upstox/callback?code=abc&state=tampered")
    assert bad_state.status_code == 400
    assert "invalid_state" in bad_state.text

    # Denied authorization handled cleanly
    denied = client.get(f"/api/v1/providers/upstox/callback?error=access_denied&state={state}")
    assert denied.status_code == 400
    assert "denied_authorization" in denied.text

    # Valid code exchange -> connected; ZERO secret or token in HTML or status JSON!
    cb = client.get(f"/api/v1/providers/upstox/callback?code=goodcode&state={state}")
    assert cb.status_code == 200
    assert FAKE_SECRET not in cb.text
    assert FAKE_TOKEN not in cb.text

    st = client.get("/api/v1/providers/upstox/status").json()
    assert st["status"] == "connected"
    assert st["mode"] == "read_only"
    assert FAKE_SECRET not in str(st)
    assert FAKE_TOKEN not in str(st)
    assert store.is_file()

    # Expiry check after 3:30 AM IST next day
    expired_mgr = UpstoxAuthManager(
        api_key=FAKE_KEY,
        api_secret=FAKE_SECRET,
        analytics_token="",
        token_store_path=store,
        clock=lambda: now + timedelta(days=1),
    )
    assert expired_mgr.status()["status"] == "expired_token"
    assert expired_mgr.get_active_token() is None

    # Disconnect deletes token safely
    disc = client.post("/api/v1/providers/upstox/disconnect").json()
    assert disc["status"] == "authorization_required"
    assert not store.is_file()


@pytest.mark.parametrize(
    "status_code,json_body,expected_code",
    [
        (401, {"message": f"bad {FAKE_SECRET}"}, "invalid_credentials"),
        (403, {"message": "forbidden"}, "insufficient_access"),
        (429, {"message": "rate limit"}, "rate_limited"),
        (500, {"message": "boom"}, "provider_error"),
        (200, {"no_token": True}, "malformed_response"),
    ],
)
def test_token_exchange_errors_scrub_secrets(status_code: int, json_body: dict, expected_code: str):
    mgr = _make_mgr(lambda req: httpx.Response(status_code, json=json_body))
    state = parse_qs(urlparse(mgr.create_authorization_url()["authorize_url"]).query)["state"][0]
    with pytest.raises(UpstoxAuthError) as exc:
        mgr.handle_callback(code="bad", state=state)
    assert exc.value.code == expected_code
    assert FAKE_SECRET not in str(exc.value)


def test_token_exchange_timeout_and_probe_quote_mocked():
    def timeout_handler(req: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out", request=req)

    mgr_t = _make_mgr(timeout_handler)
    state = parse_qs(urlparse(mgr_t.create_authorization_url()["authorize_url"]).query)["state"][0]
    with pytest.raises(UpstoxAuthError) as exc:
        mgr_t.handle_callback(code="c", state=state)
    assert exc.value.code == "timeout"

    # Successful read-only quote probe
    def quote_handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/v2/market-quote/quotes"
        assert req.headers["Authorization"] == f"Bearer {FAKE_TOKEN}"
        return httpx.Response(
            200,
            json={"status": "success", "data": {"NSE_EQ:RELIANCE": {"last_price": 1250.5, "volume": 1000}}},
        )

    mgr_q = _make_mgr(quote_handler, api_key="", api_secret="", analytics=FAKE_TOKEN)
    probe = mgr_q.probe_quote("NSE_EQ|INE002A01018")
    assert probe["http_status"] == 200
    assert probe["freshness"] == "ok"
    assert "last_price" in probe["fields_present"]
    assert FAKE_TOKEN not in str(probe)


def test_load_ignored_env_file_returns_names_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    env_file = tmp_path / ".env"
    env_file.write_text("SAMPLE_UPSTOX_TEST_KEY=super-secret-value\n# comment\n", encoding="utf-8")
    monkeypatch.delenv("SAMPLE_UPSTOX_TEST_KEY", raising=False)
    loaded = load_ignored_env_file(env_file)
    assert loaded == ["SAMPLE_UPSTOX_TEST_KEY"]
    assert "super-secret-value" not in str(loaded)
