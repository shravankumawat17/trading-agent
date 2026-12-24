from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import httpx
from fastapi.testclient import TestClient

from research_app.api import create_app
from research_app.contracts import (
    AssetType,
    DataStatus,
    EvidenceRef,
    InstrumentIdentity,
    Rights,
    SourceObservation,
)
from research_app.instruments.registry import parse_upstox_instrument_file
from research_app.runtime.service import IntegratedService


def test_debt_rows_excluded_and_nse_bse_equities_distinct():
    rows = [
        {
            "instrument_key": "NSE_EQ|INE467B01029",
            "exchange": "NSE",
            "segment": "NSE_EQ",
            "isin": "INE467B01029",
            "name": "TATA CONSULTANCY SERV LT",
            "trading_symbol": "TCS",
            "instrument_type": "EQ",
            "security_type": "NORMAL",
            "lot_size": 1,
        },
        {
            "instrument_key": "BSE_EQ|INE467B01029",
            "exchange": "BSE",
            "segment": "BSE_EQ",
            "isin": "INE467B01029",
            "name": "TATA CONSULTANCY SERVICES LTD.",
            "trading_symbol": "TCS",
            "instrument_type": "A",
            "lot_size": 1,
        },
        {
            "instrument_key": "NSE_EQ|INE729N07073",
            "exchange": "NSE",
            "segment": "NSE_EQ",
            "isin": "INE729N07073",
            "name": "TCSL 8.25% 2027",
            "trading_symbol": "825TCSL27",
            "instrument_type": "N0",
            "security_type": "NORMAL",
            "lot_size": 1,
        },
        {
            "instrument_key": "NSE_EQ|IN000231C026",
            "exchange": "NSE",
            "segment": "NSE_EQ",
            "isin": "IN000231C026",
            "name": "GOI STRIPS C 220231",
            "trading_symbol": "220231GS",
            "instrument_type": "GS",
            "security_type": "NORMAL",
            "lot_size": 1,
        },
    ]
    parsed = parse_upstox_instrument_file(rows)
    ids = {rec.identity.instrument_id for rec in parsed.records}
    assert ids == {"eq:NSE:INE467B01029", "eq:BSE:INE467B01029"}
    assert all(rec.identity.asset_type == AssetType.EQUITY for rec in parsed.records)
    assert len(parsed.records) == 2


def test_auth_boundary_blocks_unauthenticated_api_when_token_configured(monkeypatch):
    monkeypatch.setenv("APP_ACCESS_TOKEN", "secret-owner-token-123")
    app = create_app(database_url="", seed_golden=False)
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["auth_mode"] == "token-required"
    assert "secret-owner-token-123" not in health.text

    unauth_get = client.get("/api/v1/sessions")
    assert unauth_get.status_code == 401
    assert unauth_get.json()["code"] == "AUTH_REQUIRED"

    unauth_post = client.post("/api/v1/sessions", headers={"Idempotency-Key": "k1"}, json={"title": "Test"})
    assert unauth_post.status_code == 401

    login = client.post("/api/v1/auth/session", json={"token": "secret-owner-token-123"})
    assert login.status_code == 200
    assert login.json()["authenticated"] is True

    authed_get = client.get("/api/v1/sessions")
    assert authed_get.status_code == 200


def test_chat_privacy_routing_blocks_upstox_from_nvidia_and_allows_synthetic(monkeypatch, tmp_path):
    monkeypatch.setenv("CHAT_EVIDENCE_DIR", str(tmp_path / "ev"))
    monkeypatch.setenv("MODEL_PROVIDER", "nvidia")
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-TEST-SECRET-MUST-NOT-LEAK-1234567890")
    monkeypatch.setenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")

    outbound: list[tuple[str, str]] = []

    def fake_httpx_post(url: str, **kwargs):
        body = str(kwargs.get("json", ""))
        outbound.append((url, body))
        req = httpx.Request("POST", url)
        if "integrate.api.nvidia.com" in url:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "Synthetic public reply."}}], "usage": {"total_tokens": 12}},
                request=req,
            )
        return httpx.Response(
            200,
            json={"message": {"content": "Local model grounded reply."}, "prompt_eval_count": 5, "eval_count": 6},
            request=req,
        )

    monkeypatch.setattr(httpx, "post", fake_httpx_post)

    # Minimal in-memory stub of IntegratedService storage methods for isolated privacy check
    class _StubService(IntegratedService):
        def __init__(self):
            self.owner_id = "owner-local"
            self._sessions = {"s1": {"id": "s1", "title": "Test"}}
            self._msgs: list[dict] = []

        def get_session(self, session_id: str):
            return self._sessions.get(session_id)

        def append_message(self, **kwargs):
            mid = f"m-{len(self._msgs) + 1}"
            self._msgs.append({"id": mid, **kwargs})
            return mid

        def list_messages(self, session_id: str):
            return list(self._msgs)

        def get_report(self, run_id: str, version: int = 1):
            return None

        def get_evidence(self, evidence_id: str):
            return self._load_chat_evidence(evidence_id)

    svc = _StubService()

    # 1) Allowed synthetic prompt (no private history, synthetic hosted-permitted evidence) -> reaches NVIDIA
    monkeypatch.setenv("DATA_PROVIDER", "synthetic")
    res_synth = svc.chat_with_assistant("s1", "Compare synthetic equity options")
    assert res_synth["provider"] == "nvidia"
    assert res_synth["evidence_ids"]
    assert svc.get_evidence(res_synth["evidence_ids"][0]) is not None
    assert svc.get_evidence("non-existent-evidence") is None
    assert any("integrate.api.nvidia.com" in u for u, _ in outbound)

    # 2) Live Upstox restricted quote -> MUST NOT reach NVIDIA; routes to local Ollama
    outbound.clear()
    monkeypatch.setenv("DATA_PROVIDER", "upstox")
    now = datetime(2026, 12, 24, 5, 0, tzinfo=UTC)
    restricted_obs = SourceObservation(
        instrument_id="eq:NSE:INE002A01018",
        kind="quote",
        value=Decimal("1228.70"),
        unit="INR",
        observed_at=now,
        available_at=now,
        retrieved_at=now,
        status=DataStatus.OK,
        evidence=EvidenceRef(
            evidence_id="upstox-quote-reliance-1",
            source_id="upstox",
            artifact_id="art-1",
            digest="sha256-test",
            locator="https://api.upstox.com/v2/market-quote/quotes",
            retrieved_at=now,
            rights=Rights(
                source_id="upstox",
                local_model=True,
                hosted_model=False,
                export=False,
            ),
        ),
    )
    inst = InstrumentIdentity(
        instrument_id="eq:NSE:INE002A01018",
        name="RELIANCE INDUSTRIES LTD",
        asset_type=AssetType.EQUITY,
        symbol="RELIANCE",
        isin="INE002A01018",
        exchange="NSE",
        provider_keys={"upstox": "NSE_EQ|INE002A01018"},
    )
    import research_app.runtime.market_data as md

    monkeypatch.setattr(md, "match_instruments_for_text", lambda q, limit=8: [inst])
    monkeypatch.setattr(
        md,
        "live_quotes_with_observations",
        lambda ids: (
            {
                "eq:NSE:INE002A01018": {
                    "latest_price_inr": "1228.70",
                    "status": "ok",
                    "quote_status": "current",
                    "observed_at": now.isoformat(),
                    "evidence_id": "upstox-quote-reliance-1",
                    "source_id": "upstox",
                }
            },
            [restricted_obs],
        ),
    )

    res_live = svc.chat_with_assistant("s1", "What is Reliance price?")
    assert res_live["provider"] == "ollama-local"
    assert not any("integrate.api.nvidia.com" in u for u, _ in outbound)
    assert any("127.0.0.1:11434" in u for u, _ in outbound)
    assert "upstox-quote-reliance-1" in res_live["evidence_ids"]
    ev_loaded = svc.get_evidence("upstox-quote-reliance-1")
    assert ev_loaded is not None
    assert ev_loaded.source_id == "upstox"
