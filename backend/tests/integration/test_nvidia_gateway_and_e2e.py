"""Integration tests covering NvidiaModelGateway error handling, secret hygiene, and integrated API."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from research_app.api import create_app
from research_app.models.gateway import (
    FakeModelGateway,
    ModelGatewayError,
    NvidiaModelGateway,
    gateway_from_environment,
    reject_paid_provider,
)

FAKE_SECRET = "nvapi-TEST-SECRET-MUST-NOT-LEAK-1234567890"


def _patch_httpx_post(monkeypatch: pytest.MonkeyPatch, handler):
    def fake_post(url: str, **kwargs):
        request = httpx.Request("POST", url, headers=kwargs.get("headers"), json=kwargs.get("json"))
        resp = handler(request)
        if getattr(resp, "_request", None) is None:
            resp._request = request
        return resp

    monkeypatch.setattr(httpx, "post", fake_post)


def test_r2_14_nvidia_gateway_mocked_success(monkeypatch: pytest.MonkeyPatch):
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "Deterministic mocked NVIDIA summary."}}],
                "usage": {"total_tokens": 42},
            },
        )

    _patch_httpx_post(monkeypatch, handler)
    gw = NvidiaModelGateway(api_key=FAKE_SECRET, model="meta/llama-3.1-8b-instruct", max_tokens=64)
    result, usage = gw.generate("Test prompt", allowed_tools=frozenset({"shell"}))
    assert result.summary == "Deterministic mocked NVIDIA summary."
    assert result.tool_requests == []
    assert result.synthetic is False
    assert usage.calls == 1
    assert usage.tokens == 42
    assert usage.provider == "nvidia"
    assert captured["auth"] == f"Bearer {FAKE_SECRET}"


@pytest.mark.parametrize(
    "status_code,body",
    [
        (401, {"error": "Unauthorized"}),
        (403, {"error": "Forbidden"}),
        (429, {"error": "Rate limited"}),
        (200, {"choices": [{"message": {"content": ""}}], "usage": {"total_tokens": 10}}),
        (200, {"choices": [], "usage": {"total_tokens": 10}}),
        (200, {"choices": [{"message": {"content": "ok"}}], "usage": {"total_tokens": -1}}),
    ],
)
def test_r2_14_nvidia_gateway_errors_do_not_leak_secret(monkeypatch: pytest.MonkeyPatch, status_code: int, body: dict):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=body)

    _patch_httpx_post(monkeypatch, handler)
    gw = NvidiaModelGateway(api_key=FAKE_SECRET, model="meta/llama-3.1-8b-instruct")
    with pytest.raises(ModelGatewayError) as exc_info:
        gw.generate("Test prompt")
    assert FAKE_SECRET not in str(exc_info.value)


def test_r2_14_nvidia_gateway_timeout_does_not_leak_secret(monkeypatch: pytest.MonkeyPatch):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("Request timed out", request=request)

    _patch_httpx_post(monkeypatch, handler)
    gw = NvidiaModelGateway(api_key=FAKE_SECRET, model="meta/llama-3.1-8b-instruct")
    with pytest.raises(ModelGatewayError) as exc_info:
        gw.generate("Test prompt")
    assert FAKE_SECRET not in str(exc_info.value)


def test_r2_15_gateway_defaults_to_fake_and_blocks_paid_providers(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("MODEL_PROVIDER", raising=False)
    gw = gateway_from_environment()
    assert isinstance(gw, FakeModelGateway)

    monkeypatch.setenv("MODEL_PROVIDER", "unknown-paid-provider")
    with pytest.raises(ModelGatewayError):
        gateway_from_environment()

    with pytest.raises(ModelGatewayError):
        reject_paid_provider("openai-paid")


def test_r3_integrated_api_seeded_golden_and_general_quant_valuation():
    app = create_app(seed_golden=True)
    client = TestClient(app)

    # Seeded session, run, report, portfolio present
    sessions = client.get("/api/v1/sessions").json()["items"]
    assert len(sessions) == 1
    assert sessions[0]["id"] == "00000000-0000-0000-0000-000000000001"

    summary = client.get("/api/v1/portfolios/00000000-0000-0000-0000-000000000003/summary")
    assert summary.status_code == 200
    data = summary.json()
    assert data["market_value_inr"] == "3700"
    assert data["cost_basis_inr"] == "3630"
    assert data["unrealized_pnl_inr"] == "70"
    assert data["synthetic"] is True

    # Add a second entry (EQ-D x 1 @ 1200 + 10 fee) -> QUANT computes general valuation
    add = client.post(
        "/api/v1/portfolios/00000000-0000-0000-0000-000000000003/entries",
        headers={"Idempotency-Key": "int-eq-d-1"},
        json={
            "instrument_id": "EQ-D",
            "kind": "buy",
            "quantity": "1",
            "price_inr": "1200",
            "fees_inr": "10",
            "executed_at": "2026-12-21T09:30:00Z",
        },
    )
    assert add.status_code == 201
    gen_sum = client.get("/api/v1/portfolios/00000000-0000-0000-0000-000000000003/summary")
    assert gen_sum.status_code == 200
    gen = gen_sum.json()
    assert gen["synthetic"] is True
    assert gen["cost_basis_inr"] == "4840.00"
    # Mark EQ-A=900 (or fixture) * 4 + EQ-D=1200 * 1 = 4800.00 -> unrealized -40.00
    assert gen["market_value_inr"] == "4800.00"
    assert gen["unrealized_pnl_inr"] == "-40.00"
