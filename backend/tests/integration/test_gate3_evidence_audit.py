"""Gate 3 tests: factual/numerical claim verification, outbound privacy, deterministic fallback, and persisted subagent task."""

from __future__ import annotations

import hashlib
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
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
from research_app.evidence.verifier import sanitize_report_claims, verify_report_draft
from research_app.models.gateway import ModelGatewayError, NvidiaModelGateway
from research_app.runtime.service import IntegratedService
from research_app.runtime.worker import run_worker_tick

NOW = datetime(2026, 12, 21, 10, tzinfo=UTC)
RIGHTS_RESTRICTED = Rights(
    source_id="upstox",
    local_storage=True,
    local_model=True,
    hosted_model=False,
    owner_display=True,
)
RIGHTS_SYNTH = Rights(
    source_id="synthetic",
    local_storage=True,
    local_model=True,
    hosted_model=True,
    owner_display=True,
)


def _ev(eid: str, inst_id: str, *, available_at: datetime = NOW, rights: Rights = RIGHTS_SYNTH) -> EvidenceRef:
    return EvidenceRef(
        evidence_id=eid,
        source_id=rights.source_id,
        artifact_id=f"art-{eid}",
        digest=hashlib.sha256(eid.encode()).hexdigest(),
        locator=f"loc://{eid}",
        instrument_id=inst_id,
        available_at=available_at,
        retrieved_at=NOW,
        rights=rights,
    )


def _base_snapshot_and_req() -> tuple[ResearchRequest, DatasetSnapshot, list[CandidateDecision]]:
    req = ResearchRequest(
        capital_inr=Decimal("5000.00"),
        asset_types=[AssetType.EQUITY],
        horizon={"unit": "month", "value": 1},
        as_of=NOW,
    )
    insts = [
        InstrumentIdentity(instrument_id="EQ-A", name="Alpha", asset_type=AssetType.EQUITY, active=True),
        InstrumentIdentity(instrument_id="EQ-D", name="Delta", asset_type=AssetType.EQUITY, active=True),
    ]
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
        ),
        SourceObservation(
            instrument_id="EQ-D",
            kind="quote",
            value=Decimal("1200.00"),
            unit="INR",
            observed_at=NOW,
            available_at=NOW,
            retrieved_at=NOW,
            status=DataStatus.OK,
            evidence=_ev("ev-d", "EQ-D"),
        ),
    ]
    snap = DatasetSnapshot(
        snapshot_id="snap-g3",
        as_of=NOW,
        digest="a" * 64,
        instruments=insts,
        observations=obs,
        synthetic=True,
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
            score=Decimal("0.2500"),
            evidence_ids=["ev-a"],
        ),
        CandidateDecision(
            instrument_id="EQ-D",
            stage=Stage.FEATURE_SCREEN,
            eligible=True,
            reason_code="ELIGIBLE",
            status="shortlisted",
            rank=2,
            price_inr=Decimal("1200.00"),
            score=Decimal("0.1000"),
            evidence_ids=["ev-d"],
        ),
    ]
    return req, snap, cands


def test_gate3_verifier_rejects_fabricated_false_value_wrong_issuer_units_future_and_conflicts():
    req, snap, cands = _base_snapshot_and_req()

    # 1. Invented evidence ID + false value + wrong issuer + wrong unit
    bad_report = ResearchReport(
        run_id="r1",
        version=1,
        as_of=NOW,
        outcome="FIXTURE",
        candidates=cands,
        claims=[
            Claim(claim_id="bad-id", text="EQ-A quote INR 900.00", kind="observed", evidence_ids=["ev-invented"]),
            Claim(claim_id="false-val", text="EQ-A quote INR 9999.00", kind="observed", evidence_ids=["ev-a"]),
            Claim(claim_id="wrong-issuer", text="EQ-A quote INR 1200.00", kind="observed", evidence_ids=["ev-d"]),
            Claim(claim_id="wrong-unit", text="EQ-A quote USD 900.00", kind="observed", evidence_ids=["ev-a"]),
            Claim(claim_id="good-obs", text="EQ-A quote INR 900.00", kind="observed", evidence_ids=["ev-a"]),
            Claim(claim_id="good-interp", text="Interpretation only", kind="interpretation", evidence_ids=["ev-a"]),
        ],
        synthetic=True,
    )
    res = verify_report_draft(request=req, snapshot=snap, report=bad_report)
    codes = {f.code for f in res.findings}
    assert "FABRICATED_CLAIM_EVIDENCE" in codes
    assert "CLAIM_VALUE_MISMATCH" in codes
    assert "CLAIM_WRONG_ISSUER" in codes
    assert "CLAIM_UNIT_MISMATCH" in codes

    cleaned, _ = sanitize_report_claims(request=req, snapshot=snap, report=bad_report)
    kept_ids = {c.claim_id for c in cleaned.claims}
    assert kept_ids == {"good-obs", "good-interp"}
    assert any("Removed unsupported claim" in lim for lim in cleaned.limitations)

    # 2. Future availability + conflicting observation
    future_obs = SourceObservation(
        instrument_id="EQ-A",
        kind="quote",
        value=Decimal("950.00"),
        unit="INR",
        observed_at=NOW,
        available_at=NOW + timedelta(hours=2),
        retrieved_at=NOW,
        status=DataStatus.OK,
        evidence=_ev("ev-a-future", "EQ-A", available_at=NOW + timedelta(hours=2)),
    )
    conflict_snap = snap.model_copy(update={"observations": [*snap.observations, future_obs]})
    res2 = verify_report_draft(
        request=req,
        snapshot=conflict_snap,
        report=ResearchReport(
            run_id="r1",
            version=1,
            as_of=NOW,
            outcome="FIXTURE",
            candidates=cands,
            claims=[],
            synthetic=True,
        ),
    )
    codes2 = {f.code for f in res2.findings}
    assert "POST_CUTOFF_EVIDENCE" in codes2
    assert "CONFLICTING_OBSERVATION" in codes2


def test_gate3_outbound_capture_blocks_restricted_and_private_payloads(monkeypatch):
    outbound_urls: list[str] = []

    def fake_post(url: str, *args, **kwargs):
        outbound_urls.append(url)
        if url.startswith("http://127.0.0.1:11434/"):
            raise httpx.ConnectError("Simulated local Ollama offline")
        raise AssertionError(f"Forbidden remote call to {url}")

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setenv("MODEL_PROVIDER", "nvidia")
    monkeypatch.setenv("NVIDIA_API_KEY", "test-key-never-sent")
    monkeypatch.setenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")

    req, snap, cands = _base_snapshot_and_req()
    restricted_snap = snap.model_copy(
        update={
            "synthetic": False,
            "observations": [
                o.model_copy(
                    update={"evidence": _ev(o.evidence.evidence_id, o.instrument_id, rights=RIGHTS_RESTRICTED)}
                )
                for o in snap.observations
            ],
        }
    )

    from research_app.models.research import analyze_snapshot

    gw = NvidiaModelGateway(api_key="test-key-never-sent", model="nvidia/nemotron-3.5-lightning-30b-a3b")
    # Restricted snapshot routes to LocalModelGateway (which fails safely when Ollama is mocked/offline), NEVER NVIDIA!
    with pytest.raises(ModelGatewayError):
        analyze_snapshot(gw, restricted_snap, cands, None, req)
    assert all("integrate.api.nvidia.com" not in u for u in outbound_urls)


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL required")
def test_gate3_worker_persisted_investigate_task_and_model_unavailable_fallback():
    db_url = os.environ["TEST_DATABASE_URL"]
    client = TestClient(create_app(database_url=db_url, seed_golden=False))
    sid = client.post("/api/v1/sessions", headers={"Idempotency-Key": "g3-s"}, json={"title": "G3"}).json()["id"]
    rid = client.post(
        f"/api/v1/sessions/{sid}/runs",
        headers={"Idempotency-Key": "g3-r"},
        json={
            "capital_inr": "5000.00",
            "asset_types": ["equity"],
            "horizon": {"unit": "calendar_day", "value": 30},
            "as_of": "2026-12-21T10:00:00Z",
        },
    ).json()["id"]

    class OfflineLocalGateway:
        def generate(self, prompt: str, *, allowed_tools=frozenset()):
            raise ModelGatewayError("Local Ollama offline")

    svc = IntegratedService(db_url)
    try:
        # snapshot -> screen -> investigate -> allocate
        for _ in range(5):
            run_worker_tick(svc, gateway=OfflineLocalGateway())

        run_data = client.get(f"/api/v1/runs/{rid}").json()
        assert run_data["status"] == "COMPLETE"

        tasks = client.get(f"/api/v1/runs/{rid}/tasks").json()["items"]
        inv_tasks = [t for t in tasks if t["task_type"] == "investigate"]
        assert len(inv_tasks) == 1
        assert inv_tasks[0]["status"] == "SUCCEEDED"
        assert inv_tasks[0]["candidate_id"] in {"EQ-A", "EQ-D"}

        inv_art = svc.get_stage_artifact(rid, f"investigation:{inv_tasks[0]['candidate_id']}")
        assert inv_art is not None
        assert inv_art["worker_result"]["status"] == "SUCCEEDED"

        rep = client.get(f"/api/v1/runs/{rid}/reports/1").json()
        assert any("Model unavailable" in lim for lim in rep["limitations"])
        assert any("Persisted coverage-audit investigation task ran" in lim for lim in rep["limitations"])
    finally:
        svc.close()
