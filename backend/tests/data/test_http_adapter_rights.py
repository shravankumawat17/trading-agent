"""DATA-06/07/09: provider HTTP failure policy, adapter caps, rights and smoke gating (offline)."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest

from research_app.contracts import AssetType, DataStatus, InstrumentIdentity, ProviderQuery
from research_app.ingestion.candles import parse_candle_interval
from research_app.ingestion.errors import (
    CancelledIngestionError,
    ErrorCategory,
    ProviderError,
    RightsDeniedError,
    UnsupportedCapabilityError,
    classify_http_status,
    parse_retry_after,
    redact_secrets,
)
from research_app.ingestion.http import AsyncRateLimiter, ProviderHTTPClient, chunked
from research_app.ingestion.rights import (
    AMFI_POLICY,
    POLICY_VERSION,
    UPSTOX_POLICY,
    RateLimitRule,
    capability_matrix,
    check_destination,
    enforce_acquisition,
    policy_summary,
    rights_for,
)
from research_app.ingestion.smoke import TOKEN_ENV, run_live_smoke
from research_app.ingestion.upstox import PROVIDER_VERSION, UpstoxAdapter
from research_app.instruments.registry import build_registry_from_upstox_file

NOW = datetime(2026, 12, 22, 4, 30, tzinfo=UTC)  # 10:00 IST Tuesday, market open
RETRIEVED = datetime(2026, 12, 22, 4, 30, tzinfo=UTC)


def _no_sleep(delays: list[float] | None = None):
    async def sleep(delay: float) -> None:
        if delays is not None:
            delays.append(delay)

    return sleep


def _identity(
    identifier: str = "eq:NSE:INE001A01010", key: str = "NSE_EQ|INE001A01010", *, isin: str | None = "INE001A01010"
) -> InstrumentIdentity:
    return InstrumentIdentity(
        instrument_id=identifier,
        name="Alpha Industries Ltd",
        asset_type=AssetType.EQUITY,
        symbol="ALPHA",
        isin=isin,
        exchange="NSE",
        provider_keys={"upstox": key} if key else {},
    )


def test_chunked_and_rate_limiter_rolling_windows():
    assert chunked([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]
    assert chunked([], 3) == []
    with pytest.raises(ValueError):
        chunked([1], 0)

    async def scenario():
        now = [0.0]
        sleeps: list[float] = []

        async def sleep(delay: float) -> None:
            sleeps.append(delay)
            now[0] += delay

        limiter = AsyncRateLimiter(
            [RateLimitRule(1, 2)],
            clock=lambda: now[0],
            sleep=sleep,
        )
        await limiter.acquire()
        await limiter.acquire()
        await limiter.acquire()
        assert sleeps == [1.0]
        assert limiter.waits == 1

    asyncio.run(scenario())


def test_http_client_policy_host_and_token_checks_precede_egress():
    transport_calls: list[httpx.Request] = []
    token_calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        transport_calls.append(request)
        return httpx.Response(200, content=b"ok")

    def token_provider() -> str:
        token_calls.append(1)
        return "test-token"

    async def scenario():
        client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(handler),
            token_provider=token_provider,
            sleep=_no_sleep(),
        )
        try:
            with pytest.raises(RightsDeniedError) as excinfo:
                await client.request("GET", "https://evil.example/data")
            assert excinfo.value.code == "HOST_NOT_ALLOWED"
            with pytest.raises(RightsDeniedError) as excinfo:
                await client.request("GET", "http://api.upstox.com/v2/news")
            assert excinfo.value.code == "HOST_NOT_ALLOWED"
            assert transport_calls == []
            assert token_calls == []

            # Allowed HTTPS host succeeds and sends the bearer token only on the request.
            response = await client.request("GET", "https://api.upstox.com/v2/news")
            assert response.status_code == 200
            assert response.attempts == 1
            assert transport_calls[0].headers["authorization"] == "Bearer test-token"
            assert client.request_count == 1
        finally:
            await client.aclose()

    asyncio.run(scenario())

    async def manual_policy_scenario():
        called: list[int] = []

        def forbidden_token() -> str:
            called.append(1)
            return "should-not-be-read"

        client = ProviderHTTPClient(
            policy=AMFI_POLICY,
            transport=httpx.MockTransport(handler),
            token_provider=forbidden_token,
            sleep=_no_sleep(),
        )
        try:
            with pytest.raises(RightsDeniedError) as excinfo:
                await client.request("GET", "https://www.amfiindia.com/")
            assert excinfo.value.code == "AUTOMATION_NOT_PERMITTED"
            assert called == []
            assert len(transport_calls) == 1  # only the earlier successful call
        finally:
            await client.aclose()

    asyncio.run(manual_policy_scenario())


def test_http_client_missing_token_cancel_and_response_cap():
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, content=b"12345")

    async def scenario():
        no_token_client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(handler),
            token_provider=lambda: None,
            sleep=_no_sleep(),
        )
        try:
            with pytest.raises(ProviderError) as excinfo:
                await no_token_client.request("GET", "https://api.upstox.com/v2/news")
            assert excinfo.value.code == "MISSING_TOKEN"
            assert excinfo.value.category == ErrorCategory.AUTH
            assert calls == []
        finally:
            await no_token_client.aclose()

        cancelled_client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(handler),
            token_provider=lambda: "tok",
            should_cancel=lambda: True,
            sleep=_no_sleep(),
        )
        try:
            with pytest.raises(CancelledIngestionError):
                await cancelled_client.request("GET", "https://api.upstox.com/v2/news")
            assert calls == []
        finally:
            await cancelled_client.aclose()

        small_client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(handler),
            token_provider=lambda: "tok",
            max_response_bytes=4,
            sleep=_no_sleep(),
        )
        try:
            with pytest.raises(ProviderError) as excinfo:
                await small_client.request("GET", "https://api.upstox.com/v2/news")
            assert excinfo.value.code == "RESPONSE_TOO_LARGE"
            assert len(calls) == 1
        finally:
            await small_client.aclose()

    asyncio.run(scenario())


def test_http_client_retries_timeouts_429_and_5xx_with_backoff():
    async def scenario():
        # Timeout twice then success.
        timeout_calls: list[int] = []

        def timeout_handler(request: httpx.Request) -> httpx.Response:
            timeout_calls.append(1)
            if len(timeout_calls) < 3:
                raise httpx.ReadTimeout("timed out", request=request)
            return httpx.Response(200, content=b"ok")

        delays: list[float] = []
        client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(timeout_handler),
            token_provider=lambda: "tok",
            max_attempts=3,
            base_backoff_seconds=0.5,
            sleep=_no_sleep(delays),
            jitter=lambda: 1.0,
        )
        try:
            response = await client.request("GET", "https://api.upstox.com/v2/news")
            assert response.status_code == 200
            assert response.attempts == 3
            assert delays == [0.5, 1.0]
            assert client.request_count == 3
        finally:
            await client.aclose()

        # 429 honours Retry-After, and rejects a Retry-After beyond the configured cap.
        rate_calls: list[int] = []

        def rate_handler(request: httpx.Request) -> httpx.Response:
            rate_calls.append(1)
            if len(rate_calls) == 1:
                return httpx.Response(429, headers={"Retry-After": "2"}, content=b"slow down")
            return httpx.Response(200, content=b"ok")

        delays = []
        client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(rate_handler),
            token_provider=lambda: "tok",
            max_attempts=3,
            sleep=_no_sleep(delays),
            jitter=lambda: 1.0,
        )
        try:
            response = await client.request("GET", "https://api.upstox.com/v2/news")
            assert response.status_code == 200
            assert delays == [2.0]
        finally:
            await client.aclose()

        def huge_retry_handler(request: httpx.Request) -> httpx.Response:
            rate_calls.append(1)
            return httpx.Response(429, headers={"Retry-After": "600"}, content=b"slow")

        client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(huge_retry_handler),
            token_provider=lambda: "tok",
            max_attempts=3,
            max_retry_after_seconds=60.0,
            sleep=_no_sleep(),
        )
        try:
            before = len(rate_calls)
            with pytest.raises(ProviderError) as excinfo:
                await client.request("GET", "https://api.upstox.com/v2/news")
            assert excinfo.value.code == "HTTP_429"
            assert excinfo.value.retryable is True
            assert excinfo.value.retry_after == 600.0
            assert excinfo.value.http_status == 429
            assert len(rate_calls) == before + 1
        finally:
            await client.aclose()

        # 5xx retries and maps to ERROR.
        server_calls: list[int] = []

        def server_handler(request: httpx.Request) -> httpx.Response:
            server_calls.append(1)
            if len(server_calls) == 1:
                return httpx.Response(503, content=b"unavailable")
            return httpx.Response(200, content=b"ok")

        delays = []
        client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(server_handler),
            token_provider=lambda: "tok",
            sleep=_no_sleep(delays),
            jitter=lambda: 1.0,
        )
        try:
            response = await client.request("GET", "https://api.upstox.com/v2/news")
            assert response.status_code == 200
            assert len(server_calls) == 2
            assert delays == [0.5]
        finally:
            await client.aclose()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("status", "category", "code", "retryable", "data_status"),
    [
        (401, ErrorCategory.AUTH, "HTTP_401", False, DataStatus.BLOCKED),
        (403, ErrorCategory.ENTITLEMENT, "HTTP_403", False, DataStatus.BLOCKED),
        (404, ErrorCategory.NOT_FOUND, "HTTP_404", False, DataStatus.MISSING),
        (408, ErrorCategory.TIMEOUT, "HTTP_408", True, DataStatus.ERROR),
        (429, ErrorCategory.RATE_LIMIT, "HTTP_429", True, DataStatus.ERROR),
        (500, ErrorCategory.SERVER, "HTTP_500", True, DataStatus.ERROR),
        (503, ErrorCategory.SERVER, "HTTP_503", True, DataStatus.ERROR),
        (400, ErrorCategory.INVALID_REQUEST, "HTTP_400", False, DataStatus.ERROR),
        (418, ErrorCategory.UNKNOWN, "HTTP_418", False, DataStatus.ERROR),
    ],
)
def test_http_status_classification_table(status, category, code, retryable, data_status):
    classification = classify_http_status(status, b"synthetic")
    assert classification.category == category
    assert classification.code == code
    assert classification.retryable is retryable
    assert classification.status == data_status
    error = classification.to_error(http_status=status, retry_after=3.0, secrets=("synthetic",))
    assert error.http_status == status
    assert error.retry_after == 3.0
    assert "synthetic" not in error.message


def test_http_401_redacts_token_and_does_not_retry():
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(401, content=b"bad bearer SUPER-SECRET-TOKEN")

    async def scenario():
        client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(handler),
            token_provider=lambda: "SUPER-SECRET-TOKEN",
            sleep=_no_sleep(),
        )
        try:
            with pytest.raises(ProviderError) as excinfo:
                await client.request("GET", "https://api.upstox.com/v2/news")
            assert excinfo.value.code == "HTTP_401"
            assert excinfo.value.status == DataStatus.BLOCKED
            assert len(calls) == 1
            assert "SUPER-SECRET-TOKEN" not in excinfo.value.message
            assert "[REDACTED]" in excinfo.value.message
            assert "SUPER-SECRET-TOKEN" not in str(excinfo.value)
        finally:
            await client.aclose()

    asyncio.run(scenario())


def test_redaction_and_retry_after_parsing():
    assert "abc123" not in redact_secrets("Bearer abc123 and token=xyz", ("abc123", "xyz"))
    assert redact_secrets("Authorization: Bearer abc123") == "Authorization: Bearer [REDACTED]"
    assert parse_retry_after(None) is None
    assert parse_retry_after("") is None
    assert parse_retry_after("2.5") == 2.5
    assert parse_retry_after("not-a-number") is None
    assert parse_retry_after("Wed, 21 Oct 2015 07:28:00 GMT", now=datetime(2015, 10, 21, 7, 27, 30, tzinfo=UTC)) == 30.0


def _valid_candles_payload() -> bytes:
    return json.dumps(
        {
            "status": "success",
            "data": {
                "candles": [
                    ["2026-12-17T00:00:00+05:30", "100", "102", "99", "101", "1000", "10"],
                    ["2026-12-18T00:00:00+05:30", "101", "103", "100", "102", "1100", "11"],
                ]
            },
        }
    ).encode("utf-8")


def _adapter(client: ProviderHTTPClient, **kwargs) -> UpstoxAdapter:
    return UpstoxAdapter(client, clock=lambda: NOW, **kwargs)


def test_adapter_instruments_history_quotes_and_failures():
    requests: list[httpx.Request] = []
    instrument_rows = [
        {
            "instrument_key": "NSE_EQ|INE001A01010",
            "exchange": "NSE",
            "segment": "NSE_EQ",
            "isin": "INE001A01010",
            "name": "Alpha Industries Ltd",
            "trading_symbol": "ALPHA",
            "instrument_type": "EQ",
            "lot_size": 1,
            "tick_size": "0.05",
        },
        {
            "instrument_key": "NSE_EQ|INF204KB14I2",
            "exchange": "NSE",
            "segment": "NSE_EQ",
            "isin": "INF204KB14I2",
            "name": "Gold ETF",
            "trading_symbol": "GOLDBEES",
            "instrument_type": "ETF",
            "lot_size": 1,
        },
        {
            "instrument_key": "MCX_FO|GOLD-1",
            "exchange": "MCX",
            "segment": "MCX_FO",
            "name": "Gold Futures",
            "trading_symbol": "GOLD",
            "instrument_type": "FUT",
        },
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        path = request.url.path
        if path.endswith("complete.json.gz"):
            return httpx.Response(200, content=json.dumps(instrument_rows).encode("utf-8"))
        if "/v3/historical-candle/" in path:
            return httpx.Response(200, content=_valid_candles_payload())
        if path == "/v2/market-quote/quotes":
            raw_keys = request.url.params.get("instrument_key", "")
            keys = [key for key in raw_keys.split(",") if key]
            data = {
                key: {"last_price": "101.5", "timestamp": "2026-12-22T09:59:00+05:30", "volume": "100"} for key in keys
            }
            return httpx.Response(200, content=json.dumps({"status": "success", "data": data}).encode("utf-8"))
        return httpx.Response(404, content=b"not found")

    async def scenario():
        client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(handler),
            token_provider=lambda: "tok",
            sleep=_no_sleep(),
        )
        adapter = _adapter(client)
        try:
            instruments_result = await adapter.instruments(NOW)
            assert instruments_result.status == DataStatus.OK
            assert {i.instrument_id for i in instruments_result.instruments} == {
                "eq:NSE:INE001A01010",
                "eq:NSE:INF204KB14I2",
            }
            assert "skipped_non_cash_segments" in instruments_result.quality_flags
            assert adapter.registry.resolve(symbol="ALPHA", exchange="NSE").instrument_id == "eq:NSE:INE001A01010"

            alpha = _identity()
            history = await adapter.history(
                alpha,
                datetime(2026, 12, 17, tzinfo=UTC),
                datetime(2026, 12, 18, tzinfo=UTC),
                "days/1",
            )
            assert history.status == DataStatus.OK
            assert len(history.observations) == 2
            assert history.provider_version == PROVIDER_VERSION
            assert any("/v3/historical-candle/" in request.url.path for request in requests)

            quotes = await adapter.quotes([alpha], NOW)
            assert quotes.status == DataStatus.OK
            assert len(quotes.observations) == 1
            assert quotes.observations[0].status == DataStatus.OK
            assert quotes.observations[0].value == Decimal("101.5")

            # Non-tradable fund types are explicitly unsupported, with no request.
            fund = _identity("mf:100001:DIRECT:GROWTH", key="", isin=None).model_copy(
                update={"asset_type": AssetType.MUTUAL_FUND}
            )
            before = len(requests)
            unsupported = await adapter.history(
                fund, datetime(2026, 12, 17, tzinfo=UTC), datetime(2026, 12, 18, tzinfo=UTC), "days/1"
            )
            assert unsupported.status == DataStatus.BLOCKED
            assert (unsupported.error or "").startswith("CAPABILITY_NOT_SUPPORTED")
            assert len(requests) == before

            # Missing ISIN for fundamentals fails closed before egress.
            no_isin = _identity(key="NSE_EQ|INE001A01010", isin=None)
            missing = await adapter.fundamentals(no_isin)
            assert missing.status == DataStatus.ERROR
            assert (missing.error or "").startswith("MISSING_ISIN:")
            assert len(requests) == before

            invalid_page = await adapter.news([alpha], page_number=101)
            assert invalid_page.status == DataStatus.ERROR
            assert (invalid_page.error or "").startswith("INVALID_REQUEST:")
            assert len(requests) == before

            unsupported_query = await adapter.query(ProviderQuery(capability="nav", as_of=NOW))
            assert unsupported_query.status == DataStatus.BLOCKED
            assert (unsupported_query.error or "").startswith("CAPABILITY_NOT_SUPPORTED:")
            assert len(requests) == before
        finally:
            await client.aclose()

    asyncio.run(scenario())


def test_adapter_history_chunks_and_cancels_without_egress():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, content=json.dumps({"status": "success", "data": {"candles": []}}).encode())

    async def scenario():
        client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(handler),
            token_provider=lambda: "tok",
            sleep=_no_sleep(),
        )
        adapter = _adapter(client)
        try:
            result = await adapter.history(
                _identity(),
                datetime(2005, 1, 1, tzinfo=UTC),
                datetime(2026, 1, 1, tzinfo=UTC),
                "days/1",
            )
            assert result.status == DataStatus.MISSING
            assert len(requests) == 3
            assert "no_candles_returned" in result.quality_flags

            cancelled = UpstoxAdapter(
                client,
                clock=lambda: NOW,
                cancel_check=lambda: True,
            )
            before = len(requests)
            cancelled_result = await cancelled.history(
                _identity(), datetime(2026, 12, 17, tzinfo=UTC), datetime(2026, 12, 18, tzinfo=UTC), "days/1"
            )
            assert cancelled_result.status == DataStatus.BLOCKED
            assert (cancelled_result.error or "").startswith("CANCELLED:")
            assert len(requests) == before
        finally:
            await client.aclose()

    asyncio.run(scenario())


def test_adapter_quotes_batch_cap_500_and_stale_classification():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raw_keys = request.url.params.get("instrument_key", "")
        keys = [key for key in raw_keys.split(",") if key]
        data = {key: {"last_price": "10", "timestamp": "2026-12-22T09:59:00+05:30"} for key in keys}
        return httpx.Response(200, content=json.dumps({"status": "success", "data": data}).encode("utf-8"))

    async def scenario():
        client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(handler),
            token_provider=lambda: "tok",
            sleep=_no_sleep(),
        )
        adapter = _adapter(client)
        try:
            identities = [
                InstrumentIdentity(
                    instrument_id=f"eq:NSE:INE{i:09d}",
                    name=f"Synthetic {i}",
                    asset_type=AssetType.EQUITY,
                    exchange="NSE",
                    provider_keys={"upstox": f"KEY{i}"},
                )
                for i in range(501)
            ]
            result = await adapter.quotes(identities, NOW)
            assert len(requests) == 2
            assert client.request_count == 2
            assert len(result.observations) == 501
            batch_sizes = sorted(len(request.url.params.get("instrument_key", "").split(",")) for request in requests)
            assert batch_sizes == [1, 500]
        finally:
            await client.aclose()

    asyncio.run(scenario())

    stale_requests: list[httpx.Request] = []

    def stale_handler(request: httpx.Request) -> httpx.Response:
        stale_requests.append(request)
        data = {"NSE_EQ|INE001A01010": {"last_price": "101.5", "timestamp": "2026-12-19T15:29:00+05:30"}}
        return httpx.Response(200, content=json.dumps({"status": "success", "data": data}).encode("utf-8"))

    async def stale_scenario():
        client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(stale_handler),
            token_provider=lambda: "tok",
            sleep=_no_sleep(),
        )
        adapter = _adapter(client)
        try:
            result = await adapter.quotes([_identity()], NOW)
            assert result.status == DataStatus.PARTIAL
            assert result.observations[0].status == DataStatus.STALE
            assert "stale_quote" in result.observations[0].quality_flags
            assert len(stale_requests) == 1
        finally:
            await client.aclose()

    asyncio.run(stale_scenario())


def test_rights_policy_capability_matrix_and_manual_import_restrictions():
    assert PROVIDER_VERSION == "upstox-docs-2026-12-23"
    assert POLICY_VERSION == "2026-12-23"
    assert rights_for("upstox").policy_version == POLICY_VERSION

    with pytest.raises(RightsDeniedError) as excinfo:
        enforce_acquisition("amfi", "nav", network=True)
    assert excinfo.value.code == "AUTOMATION_NOT_PERMITTED"
    with pytest.raises(RightsDeniedError) as excinfo:
        enforce_acquisition("upstox", "history", network=True, rights=rights_for("amfi"))
    assert excinfo.value.code == "RIGHTS_SOURCE_MISMATCH"
    stale_rights = rights_for("upstox").model_copy(update={"policy_version": "old"})
    with pytest.raises(RightsDeniedError) as excinfo:
        enforce_acquisition("upstox", "history", network=True, rights=stale_rights)
    assert excinfo.value.code == "RIGHTS_POLICY_VERSION_MISMATCH"
    with pytest.raises(UnsupportedCapabilityError):
        enforce_acquisition("upstox", "macro", network=False)
    with pytest.raises(RightsDeniedError) as excinfo:
        check_destination(rights_for("upstox"), "hosted_model")
    assert excinfo.value.code == "DESTINATION_NOT_ENTITLED"
    check_destination(rights_for("upstox"), "local_model")
    check_destination(rights_for("upstox"), "local_storage")
    with pytest.raises(RightsDeniedError):
        check_destination(rights_for("upstox"), "export")

    matrix = {row["capability"]: row for row in capability_matrix()}
    assert matrix["history"]["upstox"] == "supported"
    assert matrix["instruments"]["upstox"] == "partial"
    assert matrix["fundamentals"]["upstox"] == "partial"
    assert matrix["news"]["upstox"] == "partial"
    assert matrix["corporate_actions"]["upstox"] == "supported"
    assert matrix["nav"]["upstox"] == "unsupported"
    assert matrix["filings"]["upstox"] == "unsupported"
    assert matrix["nav"]["amfi"] == "manual_import_only"
    assert matrix["macro"]["synthetic"] == "supported"

    summary = {row["source_id"]: row for row in policy_summary()}
    upstox = summary["upstox"]
    assert upstox["max_batch_instruments"] == 500
    assert upstox["max_batch_news"] == 30
    assert upstox["rights"]["hosted_model"] is False
    assert upstox["rights"]["local_model"] is True
    assert upstox["rights"]["export"] is False
    assert upstox["rate_limits"] == [
        {"window_seconds": 1, "max_requests": 50},
        {"window_seconds": 60, "max_requests": 500},
        {"window_seconds": 1800, "max_requests": 2000},
    ]
    assert summary["amfi"]["terms_status"] == "manual_owner_import_only"
    assert UPSTOX_POLICY.max_batch_instruments == 500


def test_smoke_requires_consent_credentials_and_reports_blocked_outcomes(monkeypatch):
    async def blocked_scenarios():
        calls: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(500)

        transport = httpx.MockTransport(handler)

        no_consent = await run_live_smoke(
            instrument_id="eq:NSE:INE001A01010",
            token="secret",
            owner_consent=False,
            transport=transport,
        )
        assert no_consent.executed is False
        assert no_consent.status == DataStatus.BLOCKED
        assert no_consent.reason == "OWNER_CONSENT_REQUIRED"
        assert no_consent.requests_made == 0
        assert calls == []
        assert "secret" not in json.dumps(no_consent.to_dict())

        no_token = await run_live_smoke(
            instrument_id="eq:NSE:INE001A01010",
            token="",
            owner_consent=True,
            transport=transport,
        )
        assert no_token.executed is False
        assert no_token.status == DataStatus.BLOCKED
        assert no_token.reason == "CREDENTIALS_NOT_CONFIGURED"
        assert calls == []

        bad_interval = await run_live_smoke(
            instrument_id="eq:NSE:INE001A01010",
            interval="days/2",
            token="secret",
            owner_consent=True,
            transport=transport,
        )
        assert bad_interval.executed is False
        assert bad_interval.status == DataStatus.BLOCKED
        assert bad_interval.reason.startswith("INVALID_INTERVAL")
        assert calls == []

        bad_window = await run_live_smoke(
            instrument_id="eq:NSE:INE001A01010",
            window_days=0,
            token="secret",
            owner_consent=True,
            transport=transport,
        )
        assert bad_window.status == DataStatus.BLOCKED
        assert bad_window.reason == "INVALID_WINDOW"
        assert calls == []

        # Explicit consent + token reaches the injected mock transport only; failures are typed.
        failed_live = await run_live_smoke(
            instrument_id="eq:NSE:INE001A01010",
            token="secret",
            owner_consent=True,
            transport=httpx.MockTransport(lambda request: httpx.Response(401, content=b"bad secret")),
            clock=lambda: NOW,
        )
        assert failed_live.executed is True
        assert failed_live.requests_made == 1
        assert failed_live.summary["instruments_status"] == "blocked"
        assert "secret" not in json.dumps(failed_live.to_dict())

    monkeypatch.delenv(TOKEN_ENV, raising=False)
    asyncio.run(blocked_scenarios())


def test_adapter_helpers_and_identity_map():
    from research_app.instruments.adapters.upstox import PROVIDER_VERSION as ADAPTER_PROVIDER_VERSION
    from research_app.instruments.adapters.upstox import (
        commodity_symbol_hints,
        fund_identity,
        provider_key_index,
    )

    assert ADAPTER_PROVIDER_VERSION == PROVIDER_VERSION
    assert "GOLD" in commodity_symbol_hints()
    assert "SILVER" in commodity_symbol_hints((" gold ", "PLATINUM"))
    fund = fund_identity(
        scheme_code="100001",
        scheme_name="Sample Equity Fund",
        plan="direct",
        option="growth",
        asset_type=AssetType.MUTUAL_FUND,
        isins=["inf000000001"],
    )
    assert fund.instrument_id == "mf:100001:DIRECT:GROWTH"
    assert fund.isin == "INF000000001"

    rows = [
        {
            "instrument_key": "NSE_EQ|INE001A01010",
            "exchange": "NSE",
            "segment": "NSE_EQ",
            "isin": "INE001A01010",
            "name": "Alpha Ltd",
            "trading_symbol": "ALPHA",
            "instrument_type": "EQ",
            "lot_size": 1,
        }
    ]
    registry, _ = build_registry_from_upstox_file(rows)
    index = provider_key_index(registry)
    assert index["NSE_EQ|INE001A01010"].instrument_id == "eq:NSE:INE001A01010"
    assert parse_candle_interval("days/1").canonical == "days/1"


def test_adapter_implements_exact_baseline_protocol_types():
    """DATA-09: adapter surface uses the frozen G0 contracts/protocols, not a parallel schema."""

    import inspect

    from research_app import contracts, protocols
    from research_app.instruments.adapters import upstox as identity_adapter

    assert identity_adapter.UpstoxAdapter is UpstoxAdapter
    for name in ("query", "instruments", "history", "quotes", "corporate_actions", "fundamentals", "news"):
        method = getattr(UpstoxAdapter, name)
        assert inspect.iscoroutinefunction(method)
    query_params = inspect.signature(UpstoxAdapter.query).parameters
    assert query_params["request"].annotation == "ProviderQuery"
    assert inspect.signature(UpstoxAdapter.query).return_annotation == "ProviderResult"
    assert inspect.signature(UpstoxAdapter.history).return_annotation == "ProviderResult"
    assert contracts.ProviderQuery is protocols.ProviderQuery
    assert contracts.ProviderResult is protocols.ProviderResult
    # Runtime structural check against the Protocol method set from G0.
    for attribute in ("query",):
        assert callable(getattr(UpstoxAdapter, attribute))
        assert callable(getattr(protocols.FinancialDataAdapter, attribute))
    for attribute in ("instruments", "history", "quotes", "query"):
        assert callable(getattr(UpstoxAdapter, attribute))
        assert callable(getattr(protocols.MarketDataAdapter, attribute))

    async def scenario():
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, content=json.dumps({"status": "success", "data": {"candles": []}}).encode())

        client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(handler),
            token_provider=lambda: "tok",
            sleep=_no_sleep(),
        )
        adapter = UpstoxAdapter(client)
        try:
            result = await adapter.query(
                protocols.ProviderQuery(
                    capability="history",
                    as_of=NOW,
                    instrument_ids=["eq:NSE:INE001A01010"],
                    start=datetime(2026, 12, 17, tzinfo=UTC),
                    end=datetime(2026, 12, 18, tzinfo=UTC),
                    interval="days/1",
                )
            )
            assert isinstance(result, contracts.ProviderResult)
            assert result.source_id == "upstox"
            assert result.status == DataStatus.ERROR
            assert result.error is not None and "INSTRUMENT_REGISTRY_EMPTY" in result.error
            assert requests == []
        finally:
            await client.aclose()

    asyncio.run(scenario())
