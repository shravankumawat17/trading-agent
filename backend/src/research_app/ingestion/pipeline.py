"""Reproducible artifact, evidence and point-in-time snapshot pipeline.

The pipeline binds raw source bytes to a content-addressed artifact, creates a
locator-addressed ``EvidenceRef`` per normalized fact, assigns monotonic revisions
when the same logical fact changes, and materializes deterministic as-of snapshots.
Repeated ingestion of identical content is a logical no-op.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from research_app.contracts import (
    DatasetSnapshot,
    DataStatus,
    EvidenceRef,
    InstrumentIdentity,
    Rights,
    SourceObservation,
)
from research_app.protocols import ArtifactStore

from .errors import CancelledIngestionError, MalformedPayloadError, RightsDeniedError
from .normalization import (
    canonical_json_bytes,
    observation_fingerprint,
    sha256_hex,
    sha256_text,
)
from .parsers import ParseResult
from .records import (
    NormalizedBar,
    NormalizedCorporateAction,
    NormalizedFiling,
    NormalizedFundamentalFact,
    NormalizedNav,
    NormalizedNewsItem,
    NormalizedQuote,
    NormalizedSeriesPoint,
    QuarantinedRecord,
)
from .rights import check_destination, enforce_acquisition

_KIND_TO_CAPABILITY = {
    "candle": "history",
    "quote": "quotes",
    "fundamental": "fundamentals",
    "corporate_action": "corporate_actions",
    "nav": "nav",
    "news": "news",
    "filing": "filings",
    "macro": "macro",
    "benchmark": "benchmark",
    "commodity_reference": "commodity_reference",
}


def _record_available_at(record: Any) -> datetime | None:
    if isinstance(record, NormalizedBar):
        return record.period_end
    if isinstance(record, NormalizedQuote):
        return record.observed_at
    if isinstance(record, NormalizedFundamentalFact):
        return record.published_at
    if isinstance(record, NormalizedCorporateAction):
        return record.announcement_date
    if isinstance(record, NormalizedNav):
        return record.available_at
    if isinstance(record, NormalizedNewsItem):
        return record.published_at
    if isinstance(record, NormalizedFiling):
        return record.published_at
    if isinstance(record, NormalizedSeriesPoint):
        return record.released_at
    return None


def _record_instrument_id(record: Any) -> str:
    if isinstance(record, NormalizedSeriesPoint):
        return record.series_id
    return record.instrument_id


def _logical_key(observation: SourceObservation) -> tuple[str, ...]:
    return (
        observation.instrument_id,
        observation.kind,
        observation.provider_record_id or "",
        observation.period_end.isoformat() if observation.period_end else "",
        observation.period_start.isoformat() if observation.period_start else "",
    )


def replay_eligibility(observation: SourceObservation, as_of: datetime) -> tuple[bool, str | None]:
    """Return whether an observation may be exposed to a historical replay as of a cutoff."""

    if observation.status in {DataStatus.BLOCKED, DataStatus.ERROR}:
        return False, "status_unusable"
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    if observation.available_at is None:
        return False, "availability_unknown"
    if observation.available_at > as_of:
        return False, "available_after_as_of"
    if observation.retrieved_at > as_of:
        return False, "retrieved_after_as_of"
    if observation.observed_at > as_of:
        return False, "observed_after_as_of"
    return True, None


@dataclass
class IngestionResult:
    source_id: str
    capability: str
    artifact_id: str
    normalized_artifact_id: str
    evidence: list[EvidenceRef] = field(default_factory=list)
    observations: list[SourceObservation] = field(default_factory=list)
    new_observations: list[SourceObservation] = field(default_factory=list)
    revisions_created: int = 0
    duplicates: int = 0
    quarantined: list[QuarantinedRecord] = field(default_factory=list)
    quality_flags: list[str] = field(default_factory=list)


@dataclass
class SnapshotResult:
    snapshot: DatasetSnapshot
    excluded: dict[str, str] = field(default_factory=dict)
    revision_count: int = 0


class DataPipeline:
    """In-memory point-in-time observation store backed by an ``ArtifactStore``."""

    def __init__(self, artifacts: ArtifactStore) -> None:
        self.artifacts = artifacts
        self._revisions: dict[tuple[str, ...], list[SourceObservation]] = {}
        self._evidence: dict[str, EvidenceRef] = {}
        self.quarantine_log: list[QuarantinedRecord] = []
        self.ingestion_log: list[dict[str, Any]] = []
        self.cursors: dict[tuple[str, str], str] = {}
        self._latest_retrieved: dict[tuple[str, str], datetime] = {}

    def _next_revision(self, key: tuple[str, ...], fingerprint: str) -> tuple[int, SourceObservation | None]:
        history = self._revisions.get(key, [])
        for existing in reversed(history):
            if observation_fingerprint(existing) == fingerprint:
                return existing.revision, existing
        revision = (history[-1].revision + 1) if history else 1
        return revision, None

    def ingest(
        self,
        *,
        source_id: str,
        capability: str,
        raw_content: bytes,
        parsed: ParseResult,
        source_url: str,
        rights: Rights | None = None,
        cancel_check: Callable[[], bool] | None = None,
        batch_cursor: str | None = None,
    ) -> IngestionResult:
        """Store raw bytes, turn parsed records into observations and retain revisions."""

        effective_rights = enforce_acquisition(source_id, capability, network=False, rights=rights)
        check_destination(effective_rights, "local_storage")
        if cancel_check is not None and cancel_check():
            raise CancelledIngestionError("ingestion cancelled before artifact storage")
        if not isinstance(raw_content, (bytes, bytearray)):
            raise TypeError("raw_content must be bytes")
        raw_bytes = bytes(raw_content)
        artifact_id = self.artifacts.put(raw_bytes, effective_rights)
        digest = sha256_hex(raw_bytes)

        result = IngestionResult(
            source_id=source_id,
            capability=capability,
            artifact_id=artifact_id,
            normalized_artifact_id="",
            quarantined=list(parsed.quarantined),
            quality_flags=parsed.quality_flags,
        )
        for record in parsed.records:
            if cancel_check is not None and cancel_check():
                raise CancelledIngestionError("ingestion cancelled during normalization")
            if record.source_id != source_id:
                raise RightsDeniedError(
                    f"Parsed record source {record.source_id!r} does not match {source_id!r}",
                    code="RIGHTS_SOURCE_MISMATCH",
                )
            observed_at = record.timestamp if isinstance(record, NormalizedBar) else None
            available_at = _record_available_at(record)
            retrieved_at = record.retrieved_at
            assert observed_at is None or observed_at.tzinfo is not None
            assert retrieved_at.tzinfo is not None
            record_instrument_id = _record_instrument_id(record)
            evidence_id = (
                f"ev:{sha256_text(f'{digest}|{source_id}|{record.source_locator}|{record_instrument_id}')[:24]}"
            )
            evidence = EvidenceRef(
                evidence_id=evidence_id,
                source_id=source_id,
                source_url=record.source_url or source_url,
                artifact_id=artifact_id,
                digest=digest,
                locator=record.source_locator,
                instrument_id=record_instrument_id,
                available_at=available_at,
                retrieved_at=retrieved_at,
                rights=effective_rights.model_copy(deep=True),
            )
            provisional = record.to_observation(evidence, revision=1)
            key = _logical_key(provisional)
            fingerprint = observation_fingerprint(provisional)
            revision, existing = self._next_revision(key, fingerprint)
            if existing is not None:
                result.duplicates += 1
                result.evidence.append(existing.evidence)
                result.observations.append(existing)
                continue
            observation = record.to_observation(evidence, revision=revision)
            if revision > 1:
                flags = list(observation.quality_flags)
                if "SOURCE_REVISION_CHANGED" not in flags:
                    flags.append("SOURCE_REVISION_CHANGED")
                observation = observation.model_copy(update={"quality_flags": flags})
            self._revisions.setdefault(key, []).append(observation)
            self._evidence[evidence.evidence_id] = evidence
            result.revisions_created += 1 if revision > 1 else 0
            result.evidence.append(evidence)
            result.observations.append(observation)
            result.new_observations.append(observation)
            capability_key = (source_id, _KIND_TO_CAPABILITY.get(observation.kind, capability))
            prior = self._latest_retrieved.get(capability_key)
            if prior is None or observation.retrieved_at > prior:
                self._latest_retrieved[capability_key] = observation.retrieved_at

        result.quarantined = list(parsed.quarantined)
        self.quarantine_log.extend(parsed.quarantined)
        if batch_cursor is not None:
            self.cursors[(source_id, capability)] = batch_cursor

        bundle = {
            "source_id": source_id,
            "capability": capability,
            "source_url": source_url,
            "raw_artifact_id": artifact_id,
            "raw_digest": digest,
            "observations": [obs.model_dump(mode="json") for obs in result.new_observations],
            "quarantined": [item.model_dump(mode="json") for item in parsed.quarantined],
        }
        normalized_bytes = canonical_json_bytes(bundle)
        result.normalized_artifact_id = self.artifacts.put(normalized_bytes, effective_rights)
        self.ingestion_log.append(
            {
                "source_id": source_id,
                "capability": capability,
                "artifact_id": artifact_id,
                "normalized_artifact_id": result.normalized_artifact_id,
                "retrieved_at": max((obs.retrieved_at for obs in result.observations), default=None),
                "duplicates": result.duplicates,
                "new": len(result.new_observations),
                "revisions_created": result.revisions_created,
                "quarantined": len(parsed.quarantined),
            }
        )
        return result

    def evidence(self, evidence_id: str) -> EvidenceRef:
        try:
            return self._evidence[evidence_id]
        except KeyError as exc:
            raise KeyError(f"Unknown evidence id: {evidence_id!r}") from exc

    def resolve_evidence(self, evidence_id: str, *, destination: str | None = None) -> tuple[EvidenceRef, bytes]:
        evidence = self.evidence(evidence_id)
        if destination is None:
            destination = next(
                (
                    scope
                    for scope in ("local_model", "owner_display", "export", "hosted_model")
                    if getattr(evidence.rights, scope)
                ),
                None,
            )
            if destination is None:
                raise RightsDeniedError(
                    f"No permitted read destination for evidence {evidence_id!r}",
                    code="DESTINATION_NOT_ENTITLED",
                )
        content = self.artifacts.get(evidence.artifact_id, destination)
        if sha256_hex(content) != evidence.digest:
            raise MalformedPayloadError(
                f"Artifact digest mismatch for evidence {evidence_id!r}", code="ARTIFACT_DIGEST_MISMATCH"
            )
        return evidence, content

    def latest_observations(self) -> list[SourceObservation]:
        latest: list[SourceObservation] = []
        for key in sorted(self._revisions):
            latest.append(self._revisions[key][-1])
        return latest

    def revision_history(self, key: tuple[str, ...] | None = None) -> list[SourceObservation]:
        if key is not None:
            return list(self._revisions.get(key, []))
        history: list[SourceObservation] = []
        for revision_key in sorted(self._revisions):
            history.extend(self._revisions[revision_key])
        return history

    def build_snapshot(
        self,
        as_of: datetime,
        *,
        instruments: list[InstrumentIdentity] | None = None,
        include_unknown_availability: bool = False,
        capability: str | None = None,
    ) -> SnapshotResult:
        """Materialize a deterministic point-in-time snapshot."""

        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("as_of must be timezone-aware")
        selected: list[SourceObservation] = []
        excluded: dict[str, str] = {}
        revision_count = 0
        for key in sorted(self._revisions):
            history = self._revisions[key]
            revision_count += 1 if len(history) > 1 else 0
            eligible: list[SourceObservation] = []
            for observation in history:
                if capability is not None and _KIND_TO_CAPABILITY.get(observation.kind) != capability:
                    continue
                ok, reason = replay_eligibility(observation, as_of)
                if ok or include_unknown_availability and reason == "availability_unknown":
                    eligible.append(observation)
                elif observation.evidence.evidence_id not in excluded:
                    excluded[observation.evidence.evidence_id] = reason or "excluded"
            if eligible:
                selected.append(max(eligible, key=lambda obs: (obs.revision, obs.retrieved_at, obs.observed_at)))
        selected.sort(
            key=lambda obs: (
                obs.instrument_id,
                obs.kind,
                obs.period_end.isoformat() if obs.period_end else "",
                obs.observed_at.isoformat(),
                obs.revision,
            )
        )
        instrument_list = sorted(instruments or [], key=lambda item: item.instrument_id)
        content = {
            "as_of": as_of.isoformat(),
            "instruments": [item.model_dump(mode="json") for item in instrument_list],
            "observations": [obs.model_dump(mode="json") for obs in selected],
        }
        digest = sha256_hex(canonical_json_bytes(content))
        snapshot = DatasetSnapshot(
            snapshot_id=f"snap:{digest[:16]}",
            as_of=as_of,
            digest=digest,
            instruments=instrument_list,
            observations=selected,
            synthetic=False,
        )
        return SnapshotResult(snapshot=snapshot, excluded=excluded, revision_count=revision_count)

    def coverage_report(self, as_of: datetime | None = None) -> dict[str, Any]:
        observations = self.latest_observations()
        if as_of is not None:
            observations = [obs for obs in observations if replay_eligibility(obs, as_of)[0]]
        by_capability: dict[str, int] = {}
        by_instrument: dict[str, int] = {}
        status_counts: dict[str, int] = {}
        flags: set[str] = set()
        for observation in observations:
            cap = _KIND_TO_CAPABILITY.get(observation.kind, observation.kind)
            by_capability[cap] = by_capability.get(cap, 0) + 1
            by_instrument[observation.instrument_id] = by_instrument.get(observation.instrument_id, 0) + 1
            status_counts[observation.status.value] = status_counts.get(observation.status.value, 0) + 1
            flags.update(observation.quality_flags)
        return {
            "observation_count": len(observations),
            "by_capability": dict(sorted(by_capability.items())),
            "by_instrument": dict(sorted(by_instrument.items())),
            "status_counts": dict(sorted(status_counts.items())),
            "quality_flags": sorted(flags),
            "quarantined_count": len(self.quarantine_log),
            "quarantined_reasons": sorted({item.reason_code for item in self.quarantine_log}),
            "revisioned_facts": sum(1 for history in self._revisions.values() if len(history) > 1),
            "cursors": {f"{source}:{cap}": cursor for (source, cap), cursor in sorted(self.cursors.items())},
        }


def build_evidence_bundle(
    *,
    pipeline: DataPipeline,
    as_of: datetime,
    capability: str,
) -> list[dict[str, Any]]:
    """Collect raw digest/locator evidence for a capability as of a cutoff."""

    snapshot = pipeline.build_snapshot(as_of, capability=capability).snapshot
    bundle: list[dict[str, Any]] = []
    for observation in snapshot.observations:
        evidence = observation.evidence
        bundle.append(
            {
                "evidence_id": evidence.evidence_id,
                "instrument_id": observation.instrument_id,
                "artifact_id": evidence.artifact_id,
                "digest": evidence.digest,
                "locator": evidence.locator,
                "revision": observation.revision,
                "source_id": evidence.source_id,
            }
        )
    return bundle


__all__ = [
    "DataPipeline",
    "IngestionResult",
    "SnapshotResult",
    "build_evidence_bundle",
    "replay_eligibility",
]
