import hashlib
from datetime import UTC
from decimal import Decimal

from .contracts import (
    AllocationPosition,
    AllocationResult,
    AssetType,
    CandidateDecision,
    DatasetSnapshot,
    DataStatus,
    EvidenceRef,
    InstrumentIdentity,
    ModelResult,
    ResearchRequest,
    Rights,
    SourceObservation,
    Stage,
)


class FixtureClock:
    def now(self):
        from datetime import datetime

        return datetime(2026, 12, 21, 10, tzinfo=UTC)


FIXTURE_INSTRUMENTS = [
    ("EQ-A", 900, True, AssetType.EQUITY),
    ("EQ-B", 6000, True, AssetType.EQUITY),
    ("EQ-C", 400, False, AssetType.EQUITY),
    ("EQ-D", 1200, True, AssetType.EQUITY),
    ("EQ-E", 500, True, AssetType.EQUITY),
    ("ETF-A", 110, True, AssetType.ETF),
    ("MF-A", 250, True, AssetType.MUTUAL_FUND),
    ("GOLD-A", 75, True, AssetType.COMMODITY_ETF),
    ("GOLD-F", 25, True, AssetType.COMMODITY_FUND),
]


class FixtureData:
    def snapshot(self, request: ResearchRequest) -> DatasetSnapshot:
        instruments = []
        observations = []
        rights = Rights(source_id="synthetic", local_storage=True, local_model=True, owner_display=True)
        for ident, price, active, kind in FIXTURE_INSTRUMENTS:
            if kind not in request.asset_types:
                continue
            instruments.append(
                InstrumentIdentity(
                    instrument_id=ident,
                    name=f"Synthetic {ident}",
                    asset_type=kind,
                    active=active,
                    minimum_purchase_inr=Decimal(100)
                    if kind in (AssetType.MUTUAL_FUND, AssetType.COMMODITY_FUND)
                    else None,
                )
            )
            digest = hashlib.sha256(f"{ident}:{price}".encode()).hexdigest()
            evidence = EvidenceRef(
                evidence_id=f"evidence-{ident}",
                source_id="synthetic",
                artifact_id=f"fixture-{ident}",
                digest=digest,
                locator="synthetic quote",
                instrument_id=ident,
                available_at=request.as_of,
                retrieved_at=request.as_of,
                rights=rights,
            )
            observations.append(
                SourceObservation(
                    instrument_id=ident,
                    kind="nav" if kind in (AssetType.MUTUAL_FUND, AssetType.COMMODITY_FUND) else "quote",
                    value=Decimal(price),
                    unit="INR",
                    observed_at=request.as_of,
                    available_at=request.as_of,
                    retrieved_at=request.as_of,
                    status=DataStatus.STALE if ident == "EQ-E" else DataStatus.OK,
                    evidence=evidence,
                )
            )
        digest = hashlib.sha256(request.model_dump_json().encode()).hexdigest()
        return DatasetSnapshot(
            snapshot_id=digest[:16],
            as_of=request.as_of,
            digest=digest,
            instruments=instruments,
            observations=observations,
            synthetic=True,
        )


class FixtureQuant:
    def screen(self, snapshot: DatasetSnapshot, request: ResearchRequest) -> list[CandidateDecision]:
        observations = {o.instrument_id: o for o in snapshot.observations}
        result = []
        for instrument in snapshot.instruments:
            obs = observations[instrument.instrument_id]
            price = obs.value
            if not instrument.active:
                reason, status = "NOT_TRADABLE", "excluded"
            elif obs.status != DataStatus.OK:
                reason, status = "STALE_QUOTE", "data_limited"
            elif price is None:
                reason, status = "MISSING_QUOTE", "data_limited"
            elif (instrument.minimum_purchase_inr or price * instrument.lot_size) + 10 > request.capital_inr:
                reason, status = "MINIMUM_COST_EXCEEDS_BUDGET", "excluded"
            else:
                reason, status = "ELIGIBLE", "eligible"
            result.append(
                CandidateDecision(
                    instrument_id=instrument.instrument_id,
                    stage=Stage.HARD_FILTER,
                    eligible=status == "eligible",
                    reason_code=reason,
                    status=status,
                    price_inr=price,
                    evidence_ids=[obs.evidence.evidence_id],
                )
            )
        return result

    def allocate(self, candidates: list[CandidateDecision], request: ResearchRequest) -> AllocationResult:
        # Deliberately deterministic example, not investment ranking or an optimizer.
        eligible = {c.instrument_id: c for c in candidates if c.eligible}
        positions = []
        if request.capital_inr == 5000 and {"EQ-A", "EQ-D"} <= eligible.keys():
            for ident, quantity in (("EQ-A", 4), ("EQ-D", 1)):
                price = eligible[ident].price_inr
                assert price is not None
                positions.append(
                    AllocationPosition(
                        instrument_id=ident, quantity=quantity, price_inr=price, cost_inr=price * quantity, fees_inr=10
                    )
                )
        return AllocationResult(
            capital_inr=request.capital_inr,
            positions=positions,
            cash_left_inr=request.capital_inr - sum((p.cost_inr + p.fees_inr for p in positions), Decimal(0)),
            method="synthetic_fixture_only",
            synthetic=True,
        )


class FixtureModel:
    def complete(self, prompt: str) -> ModelResult:
        return ModelResult(summary="Synthetic fixture only; no investment prediction.")


from hashlib import sha256


class FixtureArtifactStore:
    """Memory-only store for synthetic development fixtures."""

    def __init__(self):
        self._items = {}

    def put(self, content: bytes, rights: Rights) -> str:
        if not rights.local_storage:
            raise PermissionError("Storage not entitled")
        ident = sha256(content + rights.model_dump_json().encode()).hexdigest()
        self._items[ident] = (content, rights)
        return ident

    def get(self, artifact_id: str, destination: str) -> bytes:
        content, rights = self._items[artifact_id]
        permitted = {
            "local_model": rights.local_model,
            "hosted_model": rights.hosted_model,
            "owner_display": rights.owner_display,
            "export": rights.export,
        }
        if not permitted.get(destination, False):
            raise PermissionError("Destination not entitled")
        return content
