"""Optional portfolio-mark tracker with conservative reconnect semantics.

A WebSocket reconnect must never reinterpret the last stale tick as fresh data.
Marks remain stale across a disconnect and rejected/short snapshots until a new
observation strictly after the disconnect is received.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal

from research_app.contracts import DataStatus, PriceMark

LinkState = Literal["connected", "disconnected", "reconnecting"]


@dataclass
class _MarkState:
    price_inr: Decimal
    observed_at: datetime
    evidence_id: str
    status: DataStatus
    quality_flags: set[str] = field(default_factory=set)


class MarkTracker:
    """Consumes synthetic/live mark events and emits contract ``PriceMark`` values."""

    def __init__(self, *, stale_after: timedelta = timedelta(minutes=15)) -> None:
        self.link_state: LinkState = "connected"
        self.disconnected_at: datetime | None = None
        self.stale_after = stale_after
        self._states: dict[str, _MarkState] = {}
        self.events: list[dict[str, str]] = []

    def _require_aware(self, moment: datetime, field_name: str = "timestamp") -> None:
        if moment.tzinfo is None or moment.utcoffset() is None:
            raise ValueError(f"{field_name} must be timezone-aware")

    def on_tick(
        self,
        instrument_id: str,
        price_inr: Decimal,
        observed_at: datetime,
        *,
        evidence_id: str,
    ) -> PriceMark:
        self._require_aware(observed_at, "observed_at")
        if price_inr <= 0:
            raise ValueError("price_inr must be positive")
        if self.link_state != "connected":
            # Ticks received while the link is recovering are retained only as stale.
            self._mark_stale(instrument_id, "tick_during_reconnect")
            return self.mark(instrument_id)  # type: ignore[return-value]
        self._states[instrument_id] = _MarkState(
            price_inr=price_inr,
            observed_at=observed_at,
            evidence_id=evidence_id,
            status=DataStatus.OK,
            quality_flags=set(),
        )
        return PriceMark(
            instrument_id=instrument_id,
            price_inr=price_inr,
            observed_at=observed_at,
            status=DataStatus.OK,
            evidence_id=evidence_id,
        )

    def _mark_stale(self, instrument_id: str, reason: str) -> None:
        state = self._states.get(instrument_id)
        if state is None:
            return
        state.status = DataStatus.STALE
        state.quality_flags.add(reason)

    def on_disconnected(self, at: datetime) -> None:
        self._require_aware(at, "at")
        self.link_state = "disconnected"
        self.disconnected_at = at
        for instrument_id in list(self._states):
            self._mark_stale(instrument_id, "websocket_disconnected")
        self.events.append({"event": "disconnected", "at": at.isoformat()})

    def on_reconnecting(self, at: datetime) -> None:
        self._require_aware(at, "at")
        self.link_state = "reconnecting"
        self.events.append({"event": "reconnecting", "at": at.isoformat()})

    def on_reconnected(
        self,
        at: datetime,
        snapshot_marks: list[PriceMark],
    ) -> None:
        """Apply a fresh REST/snapshot after reconnect; old marks remain stale until replaced."""

        self._require_aware(at, "at")
        self.link_state = "connected"
        disconnect_cutoff = self.disconnected_at
        for instrument_id in list(self._states):
            self._mark_stale(instrument_id, "stale_across_reconnect")
        for snapshot in snapshot_marks:
            self._require_aware(snapshot.observed_at, "snapshot.observed_at")
            if disconnect_cutoff is not None and snapshot.observed_at <= disconnect_cutoff:
                self._mark_stale(snapshot.instrument_id, "stale_snapshot_rejected")
                continue
            if snapshot.status != DataStatus.OK:
                existing = self._states.get(snapshot.instrument_id)
                state = _MarkState(
                    price_inr=snapshot.price_inr,
                    observed_at=snapshot.observed_at,
                    evidence_id=snapshot.evidence_id,
                    status=snapshot.status,
                    quality_flags={"snapshot_not_ok"},
                )
                if existing is not None:
                    state.quality_flags.update(existing.quality_flags)
                self._states[snapshot.instrument_id] = state
                continue
            self._states[snapshot.instrument_id] = _MarkState(
                price_inr=snapshot.price_inr,
                observed_at=snapshot.observed_at,
                evidence_id=snapshot.evidence_id,
                status=DataStatus.OK,
                quality_flags=set(),
            )
        self.disconnected_at = None
        self.events.append({"event": "reconnected", "at": at.isoformat()})

    def mark(self, instrument_id: str, *, as_of: datetime | None = None) -> PriceMark | None:
        state = self._states.get(instrument_id)
        if state is None:
            return None
        status = state.status
        if as_of is not None:
            self._require_aware(as_of, "as_of")
            if as_of - state.observed_at > self.stale_after:
                status = DataStatus.STALE
        return PriceMark(
            instrument_id=instrument_id,
            price_inr=state.price_inr,
            observed_at=state.observed_at,
            status=status,
            evidence_id=state.evidence_id,
        )

    def marks(self, *, as_of: datetime | None = None) -> list[PriceMark]:
        return [
            mark
            for instrument_id in sorted(self._states)
            if (mark := self.mark(instrument_id, as_of=as_of)) is not None
        ]

    def quality_flags(self, instrument_id: str) -> list[str]:
        state = self._states.get(instrument_id)
        return sorted(state.quality_flags) if state else []

    def apply_prices(self, marks: list[PriceMark], *, as_of: datetime) -> list[PriceMark]:
        """Return marks classified against ``as_of`` without mutating stored freshness."""

        self._require_aware(as_of, "as_of")
        updated: list[PriceMark] = []
        for mark in marks:
            if mark.observed_at > as_of:
                updated.append(mark.model_copy(update={"status": DataStatus.BLOCKED}))
            elif as_of - mark.observed_at > self.stale_after:
                updated.append(mark.model_copy(update={"status": DataStatus.STALE}))
            else:
                updated.append(mark)
        return updated


__all__ = ["LinkState", "MarkTracker"]
