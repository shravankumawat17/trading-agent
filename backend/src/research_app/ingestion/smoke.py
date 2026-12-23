"""Owner-local consented live smoke entrypoint (never run by the coding session).

The smoke path is deliberately gated by an explicit owner consent flag and an
owner-local token environment variable. Without both it returns a blocked outcome
and performs no network egress. Output contains redacted availability/coverage
metadata only, never raw market payloads or credentials.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from research_app.contracts import DataStatus

from .artifacts import MemoryArtifactStore
from .candles import parse_candle_interval
from .errors import ProviderError
from .http import ProviderHTTPClient
from .pipeline import DataPipeline
from .rights import UPSTOX_POLICY
from .upstox import PROVIDER_VERSION, UpstoxAdapter

TOKEN_ENV = "UPSTOX_ANALYTICS_TOKEN"
CONSENT_FLAG = "--owner-consent"


@dataclass
class SmokeOutcome:
    executed: bool
    status: DataStatus
    reason: str
    source_id: str = "upstox"
    provider_version: str = PROVIDER_VERSION
    instrument_id: str | None = None
    requests_made: int = 0
    summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "executed": self.executed,
            "status": self.status.value,
            "reason": self.reason,
            "source_id": self.source_id,
            "provider_version": self.provider_version,
            "instrument_id": self.instrument_id,
            "requests_made": self.requests_made,
            "summary": self.summary,
        }


async def run_live_smoke(
    *,
    instrument_id: str,
    interval: str = "days/1",
    window_days: int = 7,
    token: str | None = None,
    owner_consent: bool = False,
    transport: httpx.AsyncBaseTransport | None = None,
    clock: Any | None = None,
    local_root: str | None = None,
) -> SmokeOutcome:
    """Run a single authorized live smoke test, or return a blocked outcome."""

    resolved_token = token if token is not None else os.environ.get(TOKEN_ENV)
    if not owner_consent:
        return SmokeOutcome(
            executed=False,
            status=DataStatus.BLOCKED,
            reason="OWNER_CONSENT_REQUIRED",
            instrument_id=instrument_id,
        )
    if not resolved_token:
        return SmokeOutcome(
            executed=False,
            status=DataStatus.BLOCKED,
            reason="CREDENTIALS_NOT_CONFIGURED",
            instrument_id=instrument_id,
        )
    try:
        parse_candle_interval(interval)
    except ValueError as exc:
        return SmokeOutcome(
            executed=False,
            status=DataStatus.BLOCKED,
            reason=f"INVALID_INTERVAL: {exc}",
            instrument_id=instrument_id,
        )
    if window_days <= 0 or window_days > 3650:
        return SmokeOutcome(
            executed=False,
            status=DataStatus.BLOCKED,
            reason="INVALID_WINDOW",
            instrument_id=instrument_id,
        )

    if local_root:
        from .artifacts import LocalArtifactStore

        store: Any = LocalArtifactStore(local_root)
    else:
        store = MemoryArtifactStore()
    pipeline = DataPipeline(store)
    client = ProviderHTTPClient(
        policy=UPSTOX_POLICY,
        token_provider=lambda: resolved_token,
        transport=transport,
        timeout_seconds=15.0,
        max_attempts=2,
    )
    adapter = UpstoxAdapter(client, pipeline=pipeline, clock=clock)
    try:
        now = clock() if clock is not None else datetime.now(tz=UTC)
        instruments_result = await adapter.instruments(now)
        rows = instruments_result.instruments
        match = next((identity for identity in rows if identity.instrument_id == instrument_id), None)
        if match is None and rows:
            matches = [identity for identity in rows if identity.symbol == instrument_id]
            if len(matches) == 1:
                match = matches[0]
        if match is None:
            return SmokeOutcome(
                executed=True,
                status=DataStatus.MISSING,
                reason="INSTRUMENT_NOT_FOUND",
                instrument_id=instrument_id,
                requests_made=client.request_count,
                summary={
                    "instruments_status": instruments_result.status.value,
                    "instrument_count": len(rows),
                },
            )
        now = clock() if clock is not None else datetime.now(tz=UTC)
        end = now
        start = now - timedelta(days=window_days)
        history_result = await adapter.history(match, start, end, interval)
        observations = history_result.observations
        date_min = min((obs.period_end for obs in observations if obs.period_end), default=None)
        date_max = max((obs.period_end for obs in observations if obs.period_end), default=None)
        summary = {
            "instruments_status": instruments_result.status.value,
            "instrument_count": len(rows),
            "history_status": history_result.status.value,
            "observation_count": len(observations),
            "missing_fields": history_result.missing_fields,
            "quality_flags": history_result.quality_flags,
            "coverage_start": date_min.isoformat() if date_min else None,
            "coverage_end": date_max.isoformat() if date_max else None,
        }
        status = history_result.status
        reason = "OK" if status == DataStatus.OK else history_result.error or "PARTIAL_OR_MISSING"
        return SmokeOutcome(
            executed=True,
            status=status,
            reason=reason,
            instrument_id=match.instrument_id,
            requests_made=client.request_count,
            summary=summary,
        )
    except ProviderError as exc:
        return SmokeOutcome(
            executed=True,
            status=exc.status,
            reason=f"{exc.code}",
            instrument_id=instrument_id,
            requests_made=client.request_count,
            summary={"error_message": exc.message},
        )
    finally:
        await adapter.aclose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Owner-local Upstox live read-only smoke test")
    parser.add_argument("--instrument", required=True, help="canonical instrument id, e.g. eq:NSE:INE...")
    parser.add_argument("--interval", default="days/1")
    parser.add_argument("--window-days", type=int, default=7)
    parser.add_argument("--local-artifacts", default=None)
    parser.add_argument("--owner-consent", action="store_true", help="explicit owner consent for live egress")
    args = parser.parse_args(argv)
    outcome = asyncio.run(
        run_live_smoke(
            instrument_id=args.instrument,
            interval=args.interval,
            window_days=args.window_days,
            owner_consent=args.owner_consent,
            local_root=args.local_artifacts,
        )
    )
    print(json.dumps(outcome.to_dict(), sort_keys=True))
    return 0 if outcome.status == DataStatus.OK else 2


if __name__ == "__main__":  # pragma: no cover - owner-local CLI
    raise SystemExit(main())
