"""Priority 3-7 tests: ranking coverage, structured claims, provider accounting, evaluation, and auth/routing."""

from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
from fastapi.testclient import TestClient

from research_app.api import create_app
from research_app.contracts import (
    AssetType,
    CandidateDecision,
    Claim,
    DatasetSnapshot,
    DataStatus,
    EvidenceRef,
    InstrumentIdentity,
    ResearchReport,
    ResearchRequest,
    Rights,
    SourceObservation,
    Stage,
)
from research_app.evaluations.metrics import evaluate_ranking_walk_forward
from research_app.evidence.verifier import sanitize_report_claims, verify_report_draft
from research_app.ingestion.http import ProviderHTTPClient
from research_app.ingestion.rights import UPSTOX_POLICY
from research_app.ingestion.upstox import UpstoxAdapter
from research_app.models.gateway import NvidiaModelGateway
from research_app.models.research import select_research_gateway
from research_app.runtime.market_data import upstox_snapshot_with_meta
from research_app.screening.engine import compute_factor_scores, hard_filter, rank_candidates

NOW = datetime(2026, 12, 22, 4, 30, tzinfo=UTC)
RIGHTS_SYNTH = Rights(
    source_id="synthetic", local_storage=True, local_model=True, hosted_model=True, owner_display=True
)


def _ev(eid: str, iid: str, ts: datetime = NOW) -> EvidenceRef:
    return EvidenceRef(
        evidence_id=eid,
        source_id="synthetic",
        artifact_id=f"art-{eid}",
        digest=hashlib.sha256(eid.encode()).hexdigest(),
        locator=f"fixture://{eid}",
        instrument_id=iid,
        available_at=ts,
        retrieved_at=ts,
        rights=RIGHTS_SYNTH,
    )


def test_priority3_sufficient_history_beats_1bar_even_with_extreme_decline():
    # 12-bar declining stock (sufficient for 1m min_bars=10) vs 1-bar stock (insufficient)
    declining_12 = [Decimal(200 - i * 8) for i in range(12)]  # 200 -> 112 (-44%)
    one_bar = [Decimal(500)]

    insts = [
        InstrumentIdentity(instrument_id="DECL-12", name="Decliner", asset_type=AssetType.EQUITY, active=True),
        InstrumentIdentity(instrument_id="ONE-BAR", name="OneBar", asset_type=AssetType.EQUITY, active=True),
    ]
    obs: list[SourceObservation] = [
        SourceObservation(
            instrument_id="DECL-12",
            kind="quote",
            value=declining_12[-1],
            unit="INR",
            observed_at=NOW,
            available_at=NOW,
            retrieved_at=NOW,
            status=DataStatus.OK,
            evidence=_ev("q-decl", "DECL-12"),
        ),
        SourceObservation(
            instrument_id="ONE-BAR",
            kind="quote",
            value=one_bar[-1],
            unit="INR",
            observed_at=NOW,
            available_at=NOW,
            retrieved_at=NOW,
            status=DataStatus.OK,
            evidence=_ev("q-one", "ONE-BAR"),
        ),
    ]
    for i, p in enumerate(declining_12):
        ts = NOW - timedelta(days=12 - i)
        obs.append(
            SourceObservation(
                instrument_id="DECL-12",
                kind="candle",
                value=p,
                unit="INR",
                observed_at=ts,
                available_at=ts,
                retrieved_at=ts,
                status=DataStatus.OK,
                evidence=_ev(f"c-decl-{i}", "DECL-12", ts),
            )
        )
    obs.append(
        SourceObservation(
            instrument_id="ONE-BAR",
            kind="candle",
            value=one_bar[0],
            unit="INR",
            observed_at=NOW - timedelta(days=1),
            available_at=NOW - timedelta(days=1),
            retrieved_at=NOW - timedelta(days=1),
            status=DataStatus.OK,
            evidence=_ev("c-one-0", "ONE-BAR", NOW - timedelta(days=1)),
        )
    )

    req = ResearchRequest(
        capital_inr=Decimal("5000.00"),
        asset_types=[AssetType.EQUITY],
        horizon={"unit": "month", "value": 1},
        as_of=NOW,
    )
    snap = DatasetSnapshot(
        snapshot_id="s-p3", as_of=NOW, digest="a" * 64, instruments=insts, observations=obs, synthetic=True
    )
    filtered = hard_filter(snap, req)
    scores, feats, meta = compute_factor_scores(snap, filtered, req)
    ranked = rank_candidates(filtered, scores, features=feats)

    assert ranked[0].instrument_id == "DECL-12"
    assert ranked[1].instrument_id == "ONE-BAR"
    assert feats["ONE-BAR"].method == "reduced_coverage_quote_fee_only"
    assert meta["counts"]["sufficient_history"] == 1
    assert meta["coverage_status"] == "partial_coverage"


def test_priority4_rejects_rupee_symbol_commas_revenue_and_percentage_claims():
    req = ResearchRequest(
        capital_inr=Decimal("5000.00"),
        asset_types=[AssetType.EQUITY],
        horizon={"unit": "month", "value": 1},
        as_of=NOW,
    )
    inst = InstrumentIdentity(instrument_id="EQ-A", name="Alpha", asset_type=AssetType.EQUITY, active=True)
    obs = [
        SourceObservation(
            instrument_id="EQ-A",
            kind="quote",
            value=Decimal("900.00"),
            unit="INR",
            observed_at=NOW,
            available_at=NOW,
            retrieved_at=NOW,
            status=DataStatus.OK,
            evidence=_ev("ev-a", "EQ-A"),
        )
    ]
    snap = DatasetSnapshot(
        snapshot_id="s-p4", as_of=NOW, digest="b" * 64, instruments=[inst], observations=obs, synthetic=True
    )
    cands = [
        CandidateDecision(
            instrument_id="EQ-A",
            stage=Stage.FEATURE_SCREEN,
            eligible=True,
            reason_code="ELIGIBLE",
            status="shortlisted",
            rank=1,
            price_inr=Decimal("900.00"),
            score=Decimal("0.0495"),
            evidence_ids=["ev-a"],
        )
    ]
    rep = ResearchReport(
        run_id="r-p4",
        version=1,
        as_of=NOW,
        outcome="FIXTURE",
        candidates=cands,
        claims=[
            Claim(claim_id="rupee-sym", text="EQ-A quote ₹9,999.00", kind="observed", evidence_ids=["ev-a"]),
            Claim(claim_id="rev-growth", text="EQ-A revenue grew 500%", kind="observed", evidence_ids=["ev-a"]),
            Claim(claim_id="neg-val", text="EQ-A quote -₹500.00", kind="observed", evidence_ids=["ev-a"]),
            Claim(
                claim_id="struct-bad-metric",
                text="EQ-A revenue",
                kind="observed",
                evidence_ids=["ev-a"],
                instrument_id="EQ-A",
                metric="revenue",
                value=Decimal(100),
                unit="INR",
            ),
            Claim(
                claim_id="valid-obs",
                text="EQ-A quote ₹900.00",
                kind="observed",
                evidence_ids=["ev-a"],
                instrument_id="EQ-A",
                metric="quote",
                value=Decimal("900.00"),
                unit="INR",
                observed_at=NOW,
            ),
        ],
        synthetic=True,
    )
    ver = verify_report_draft(request=req, snapshot=snap, report=rep)
    assert not ver.passed
    codes = {f.code for f in ver.findings}
    assert "CLAIM_VALUE_MISMATCH" in codes
    assert "UNSUPPORTED_FUNDAMENTAL_CLAIM" in codes
    assert "UNSUPPORTED_PERCENTAGE" in codes
    assert "UNSUPPORTED_METRIC" in codes

    cleaned, _ = sanitize_report_claims(request=req, snapshot=snap, report=rep)
    assert [c.claim_id for c in cleaned.claims] == ["valid-obs"]
    assert len(cleaned.rejected_claims) >= 4


def test_priority5_provider_http_usage_counts_retries_and_history_failures():
    from research_app.ingestion.artifacts import LocalArtifactStore
    from research_app.ingestion.pipeline import DataPipeline

    call_log: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        call_log.append(req.url.path)
        if req.url.path.endswith("complete.json.gz"):
            import gzip
            import json

            body = json.dumps(
                [
                    {
                        "instrument_key": "NSE_EQ|INE001A01010",
                        "trading_symbol": "ALPHA",
                        "name": "Alpha Ltd",
                        "isin": "INE001A01010",
                        "exchange": "NSE",
                        "segment": "NSE_EQ",
                        "instrument_type": "EQ",
                        "lot_size": 1,
                    }
                ]
            ).encode()
            return httpx.Response(200, content=gzip.compress(body))
        if req.url.path.endswith("/market-quote/quotes"):
            if call_log.count("/v2/market-quote/quotes") == 1:
                return httpx.Response(429, headers={"Retry-After": "0"}, text="throttled")
            return httpx.Response(
                200,
                json={
                    "status": "success",
                    "data": {
                        "NSE_EQ:ALPHA": {
                            "instrument_token": "NSE_EQ|INE001A01010",
                            "last_price": 900.0,
                            "timestamp": NOW.isoformat(),
                        }
                    },
                },
            )
        # History fails with 500 -> retries once and records history failure without crashing
        return httpx.Response(500, text="upstream error")

    async def no_sleep(_: float) -> None:
        return None

    async def run():
        client = ProviderHTTPClient(
            policy=UPSTOX_POLICY,
            transport=httpx.MockTransport(handler),
            token_provider=lambda: "tok",
            max_attempts=2,
            sleep=no_sleep,
        )
        adapter = UpstoxAdapter(client, pipeline=DataPipeline(LocalArtifactStore(Path(".local/test-artifacts"))))
        try:
            req = ResearchRequest(
                capital_inr=Decimal("5000.00"),
                asset_types=[AssetType.EQUITY],
                horizon={"unit": "month", "value": 1},
                as_of=NOW,
            )
            snap, meta = await upstox_snapshot_with_meta(req, adapter)
            usage = meta["provider_usage"]
            # 1 instruments + 2 quotes (1st 429 + 1 retry) + 2 history (500 + 1 retry) = 5 attempts!
            assert usage["attempts"] == 5
            assert usage["throttled"] == 1
            assert usage["retries"] == 2
            assert len(meta["history_failures"]) == 1
            assert meta["history_failures"][0]["disposition"] == "reduced_coverage_quote_fee_only"
            assert len(snap.observations) == 1
        finally:
            await adapter.aclose()

    from pathlib import Path

    asyncio.run(run())


def test_priority6_walk_forward_evaluation_leakage_free():
    series = {
        "WINNER": [(NOW - timedelta(days=20 - i), Decimal(100 + i * 2)) for i in range(20)],
        "LOSER": [(NOW - timedelta(days=20 - i), Decimal(120 - i)) for i in range(20)],
    }
    res = evaluate_ranking_walk_forward(series, train_size=12, test_size=6, embargo=2, synthetic=True)
    assert res["synthetic"] is True
    assert res["live_performance_verified"] is False
    assert res["ranked_top_pick"] == "WINNER"
    assert Decimal(res["ranked_net_return"]) > Decimal(res["equal_weight_net_return"])


def test_priority7_secure_cookie_and_permitted_synthetic_hosted_routing(monkeypatch):
    monkeypatch.setenv("APP_ACCESS_TOKEN", "secret-tok")
    monkeypatch.setenv("APP_DEPLOYMENT_MODE", "remote")
    c = TestClient(create_app(database_url=""))
    login = c.post("/api/v1/auth/session", json={"token": "secret-tok"})
    assert login.status_code == 200
    set_cookie = login.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert "secure" in set_cookie

    # Permitted synthetic snapshot reaches NvidiaModelGateway; restricted routes to LocalModelGateway
    gw = NvidiaModelGateway(api_key="k", model="nvidia/nemotron-3.5-lightning-30b-a3b")
    synth_snap = DatasetSnapshot(
        snapshot_id="s",
        as_of=NOW,
        digest="c" * 64,
        instruments=[],
        observations=[
            SourceObservation(
                instrument_id="EQ-A",
                kind="quote",
                value=Decimal(900),
                unit="INR",
                observed_at=NOW,
                available_at=NOW,
                retrieved_at=NOW,
                status=DataStatus.OK,
                evidence=_ev("e", "EQ-A"),
            )
        ],
        synthetic=True,
    )
    assert isinstance(select_research_gateway(gw, synth_snap), NvidiaModelGateway)
    restricted_snap = synth_snap.model_copy(update={"synthetic": False})
    assert not isinstance(select_research_gateway(gw, restricted_snap), NvidiaModelGateway)
