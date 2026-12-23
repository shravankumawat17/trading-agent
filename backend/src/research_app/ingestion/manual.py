"""Rights-checked service layer for owner-authorized manual imports."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime

from research_app.contracts import Rights

from .parsers import (
    ParseResult,
    parse_amfi_nav_text,
    parse_filings_csv,
    parse_financial_facts_csv,
    parse_series_csv,
)
from .pipeline import DataPipeline, IngestionResult
from .records import QuarantinedRecord, fragment_digest
from .rights import enforce_acquisition


class ManualImportService:
    """Parse and ingest owner-provided sanctioned data; no network egress occurs."""

    def __init__(self, pipeline: DataPipeline) -> None:
        self.pipeline = pipeline

    def import_amfi_nav(
        self,
        payload: bytes | str,
        *,
        retrieved_at: datetime,
        source_url: str,
        instrument_id_by_scheme: Mapping[str, str],
        scheme_metadata: Mapping[str, Mapping[str, str]] | None = None,
        rights: Rights | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> IngestionResult:
        effective = enforce_acquisition("amfi", "nav", network=False, rights=rights)
        parsed = parse_amfi_nav_text(
            payload,
            retrieved_at=retrieved_at,
            source_url=source_url,
            source_id="amfi",
            instrument_id_by_scheme=instrument_id_by_scheme,
            scheme_metadata=scheme_metadata,
        )
        return self.pipeline.ingest(
            source_id="amfi",
            capability="nav",
            raw_content=payload.encode("utf-8") if isinstance(payload, str) else bytes(payload),
            parsed=parsed,
            source_url=source_url,
            rights=effective,
            cancel_check=cancel_check,
        )

    def import_financial_facts(
        self,
        payload: bytes | str,
        *,
        retrieved_at: datetime,
        source_url: str,
        default_instrument_id: str | None = None,
        resolve_instrument: Callable[[dict[str, str]], str | None] | None = None,
        rights: Rights | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> IngestionResult:
        effective = enforce_acquisition("filings_manual", "fundamentals", network=False, rights=rights)
        parsed = parse_financial_facts_csv(
            payload,
            source_url=source_url,
            retrieved_at=retrieved_at,
            source_id="filings_manual",
            default_instrument_id=default_instrument_id,
            resolve_instrument=resolve_instrument,
        )
        return self.pipeline.ingest(
            source_id="filings_manual",
            capability="fundamentals",
            raw_content=payload.encode("utf-8") if isinstance(payload, str) else bytes(payload),
            parsed=parsed,
            source_url=source_url,
            rights=effective,
            cancel_check=cancel_check,
        )

    def import_filings(
        self,
        payload: bytes | str,
        *,
        retrieved_at: datetime,
        source_url: str,
        default_instrument_id: str | None = None,
        resolve_instrument: Callable[[dict[str, str]], str | None] | None = None,
        rights: Rights | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> IngestionResult:
        effective = enforce_acquisition("filings_manual", "filings", network=False, rights=rights)
        parsed = parse_filings_csv(
            payload,
            source_url=source_url,
            retrieved_at=retrieved_at,
            source_id="filings_manual",
            default_instrument_id=default_instrument_id,
            resolve_instrument=resolve_instrument,
        )
        return self.pipeline.ingest(
            source_id="filings_manual",
            capability="filings",
            raw_content=payload.encode("utf-8") if isinstance(payload, str) else bytes(payload),
            parsed=parsed,
            source_url=source_url,
            rights=effective,
            cancel_check=cancel_check,
        )

    def import_series(
        self,
        payload: bytes | str,
        *,
        retrieved_at: datetime,
        source_url: str,
        source_id: str = "owner_attested",
        capability: str | None = None,
        rights: Rights | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> IngestionResult:
        """Import macro/benchmark/commodity-reference rows (grouped by capability)."""

        if capability is not None:
            enforce_acquisition(source_id, capability, network=False, rights=rights)
        parsed = parse_series_csv(
            payload,
            source_url=source_url,
            retrieved_at=retrieved_at,
            source_id=source_id,
        )
        raw_bytes = payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
        groups: dict[str, ParseResult] = {}
        extra_quarantine = []
        for record in parsed.records:
            record_capability = record.capability
            if capability is not None and record_capability != capability:
                extra_quarantine.append(
                    QuarantinedRecord(
                        source_id=source_id,
                        source_locator=record.source_locator,
                        reason_code="CAPABILITY_MISMATCH",
                        detail=f"row capability {record_capability!r} does not match import {capability!r}",
                        fragment_digest=fragment_digest(record.model_dump(mode="json")),
                    )
                )
                continue
            groups.setdefault(record_capability, ParseResult()).records.append(record)
        if not groups:
            fallback_capability = capability or "macro"
            enforce_acquisition(source_id, fallback_capability, network=False, rights=rights)
            groups[fallback_capability] = ParseResult()
        first_group = min(groups)
        merged: IngestionResult | None = None
        for group_capability, group_parse in groups.items():
            enforce_acquisition(source_id, group_capability, network=False, rights=rights)
            if group_capability == first_group:
                group_parse.quarantined.extend(parsed.quarantined)
                group_parse.quarantined.extend(extra_quarantine)
            result = self.pipeline.ingest(
                source_id=source_id,
                capability=group_capability,
                raw_content=raw_bytes,
                parsed=group_parse,
                source_url=source_url,
                rights=rights,
                cancel_check=cancel_check,
            )
            if merged is None:
                merged = result
            else:
                merged.evidence.extend(result.evidence)
                merged.observations.extend(result.observations)
                merged.new_observations.extend(result.new_observations)
                merged.revisions_created += result.revisions_created
                merged.duplicates += result.duplicates
                merged.quarantined.extend(result.quarantined)
                merged.quality_flags = sorted(set(merged.quality_flags) | set(result.quality_flags))
        assert merged is not None
        return merged


__all__ = ["ManualImportService"]
