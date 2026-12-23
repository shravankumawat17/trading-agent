"""DATA-04/05: market calendar, missing/stale/closed semantics, NAV state and marks."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from research_app.contracts import DataStatus, EvidenceRef, PriceMark, SourceObservation
from research_app.ingestion.marks import MarkTracker
from research_app.ingestion.normalization import IST
from research_app.ingestion.rights import rights_for
from research_app.instruments.calendar import (
    MarketCalendar,
    latest_nav_state,
    parse_nav_observation_value,
)


def _nav_observation(
    *,
    value: Decimal = Decimal("123.4567"),
    period_end: datetime | None = None,
    available_at: datetime | None = None,
    retrieved_at: datetime | None = None,
    evidence_id: str = "ev:nav:1",
    status: DataStatus = DataStatus.OK,
) -> SourceObservation:
    period_end = period_end or datetime(2026, 12, 22, 23, 59, 59, 999999, tzinfo=IST)
    available_at = period_end if available_at is None else available_at
    retrieved_at = retrieved_at or datetime(2026, 12, 23, 9, 30, tzinfo=IST)
    evidence = EvidenceRef(
        evidence_id=evidence_id,
        source_id="amfi",
        source_url="https://www.amfiindia.com/spages/NAVAll.txt",
        artifact_id="sha256:" + "0" * 64,
        digest="0" * 64,
        locator="line:2",
        instrument_id="mf:100001:DIRECT:GROWTH",
        available_at=available_at,
        retrieved_at=retrieved_at,
        rights=rights_for("amfi"),
    )
    return SourceObservation(
        instrument_id="mf:100001:DIRECT:GROWTH",
        kind="nav",
        value=value,
        unit="INR",
        scale="one",
        provider_record_id="100001:2026-12-22",
        period_end=period_end,
        observed_at=period_end,
        available_at=available_at,
        retrieved_at=retrieved_at,
        revision=1,
        status=status,
        evidence=evidence,
        quality_flags=["NAV_DATE_ONLY_END_OF_DAY_IST"],
    )


def test_calendar_states_sessions_and_missing_bar_reasons():
    calendar = MarketCalendar(
        holidays={date(2026, 12, 25)},
        missing_sessions={date(2026, 12, 24)},
        suspended_instruments={"eq:NSE:SUSP"},
    )
    assert calendar.is_trading_day(date(2026, 12, 22)) is True
    assert calendar.is_trading_day(date(2026, 12, 19)) is False  # Saturday
    assert calendar.is_trading_day(date(2026, 12, 25)) is False  # holiday
    assert calendar.is_trading_day(date(2026, 12, 24)) is False  # data unavailable

    assert calendar.status_at(datetime(2026, 12, 26, 10, 0, tzinfo=IST)).state == "weekend"
    assert calendar.status_at(datetime(2026, 12, 26, 10, 0, tzinfo=IST)).reason == "WEEKEND"
    holiday = calendar.status_at(datetime(2026, 12, 25, 10, 0, tzinfo=IST))
    assert holiday.state == "holiday" and holiday.reason == "TRADING_HOLIDAY"
    unavailable = calendar.status_at(datetime(2026, 12, 24, 10, 0, tzinfo=IST))
    assert unavailable.state == "data_unavailable" and unavailable.reason == "EXCHANGE_DATA_UNAVAILABLE"
    pre_open = calendar.status_at(datetime(2026, 12, 22, 9, 0, tzinfo=IST))
    assert pre_open.state == "pre_open" and pre_open.is_open is False
    opened = calendar.status_at(datetime(2026, 12, 22, 10, 0, tzinfo=IST))
    assert opened.state == "open" and opened.is_open is True
    assert opened.session_open == datetime(2026, 12, 22, 9, 15, tzinfo=IST)
    assert opened.session_close == datetime(2026, 12, 22, 15, 30, tzinfo=IST)
    closed = calendar.status_at(datetime(2026, 12, 22, 16, 0, tzinfo=IST))
    assert closed.state == "closed" and closed.is_open is False

    # Special session overrides opening/closing times without inventing holidays.
    special = MarketCalendar(special_sessions={date(2026, 12, 23): (time(9, 0), time(17, 0))})
    special_status = special.status_at(datetime(2026, 12, 23, 16, 30, tzinfo=IST))
    assert special_status.state == "open" and special_status.is_open is True

    plain = MarketCalendar(holidays={date(2026, 12, 25)})
    assert plain.last_trading_day(date(2026, 12, 27)) == date(2026, 12, 24)
    assert plain.missing_session_dates(
        {date(2026, 12, 17), date(2026, 12, 18)}, date(2026, 12, 14), date(2026, 12, 18)
    ) == [
        date(2026, 12, 14),
        date(2026, 12, 15),
        date(2026, 12, 16),
    ]

    assert calendar.missing_bar_reason("eq:NSE:SUSP", date(2026, 12, 22)) == "INSTRUMENT_SUSPENDED"
    assert calendar.missing_bar_reason("eq:NSE:X", date(2026, 12, 19)) == "WEEKEND"
    assert calendar.missing_bar_reason("eq:NSE:X", date(2026, 12, 25)) == "TRADING_HOLIDAY"
    assert calendar.missing_bar_reason("eq:NSE:X", date(2026, 12, 24)) == "EXCHANGE_DATA_UNAVAILABLE"
    assert calendar.missing_bar_reason("eq:NSE:X", date(2026, 12, 22)) == "NO_TRADE_RECORDED"


def test_quote_freshness_stale_closed_preopen_suspended_and_future():
    calendar = MarketCalendar(suspended_instruments={"eq:NSE:SUSP"})
    as_of_open = datetime(2026, 12, 22, 10, 0, tzinfo=IST)

    fresh = calendar.classify_quote(datetime(2026, 12, 22, 9, 55, tzinfo=IST), as_of_open, instrument_id="eq:NSE:X")
    assert fresh.status == DataStatus.OK
    assert fresh.quality_flags == []
    assert fresh.is_live is True

    stale = calendar.classify_quote(datetime(2026, 12, 22, 9, 0, tzinfo=IST), as_of_open, instrument_id="eq:NSE:X")
    assert stale.status == DataStatus.STALE
    assert "stale_quote" in stale.quality_flags
    assert stale.is_live is False

    prior_day = calendar.classify_quote(
        datetime(2026, 12, 21, 15, 29, tzinfo=IST), as_of_open, instrument_id="eq:NSE:X"
    )
    assert prior_day.status == DataStatus.STALE and "stale_quote" in prior_day.quality_flags

    suspended = calendar.classify_quote(
        datetime(2026, 12, 22, 9, 55, tzinfo=IST), as_of_open, instrument_id="eq:NSE:SUSP"
    )
    assert suspended.status == DataStatus.BLOCKED and "instrument_suspended" in suspended.quality_flags
    assert suspended.age_seconds is None

    missing = calendar.classify_quote(None, as_of_open, instrument_id="eq:NSE:X")
    assert missing.status == DataStatus.MISSING and "missing_quote" in missing.quality_flags

    future = calendar.classify_quote(datetime(2026, 12, 22, 10, 5, tzinfo=IST), as_of_open, instrument_id="eq:NSE:X")
    assert future.status == DataStatus.BLOCKED and "quote_after_as_of" in future.quality_flags

    closed_as_of = datetime(2026, 12, 22, 16, 0, tzinfo=IST)
    closed_ok = calendar.classify_quote(
        datetime(2026, 12, 22, 15, 29, tzinfo=IST), closed_as_of, instrument_id="eq:NSE:X"
    )
    assert closed_ok.status == DataStatus.OK
    assert "market_closed_last_session_close" in closed_ok.quality_flags
    assert closed_ok.is_live is False

    pre_open_as_of = datetime(2026, 12, 22, 9, 0, tzinfo=IST)
    prior_close_ok = calendar.classify_quote(
        datetime(2026, 12, 21, 15, 29, tzinfo=IST), pre_open_as_of, instrument_id="eq:NSE:X"
    )
    assert prior_close_ok.status == DataStatus.OK
    assert "market_pre_open_last_session_close" in prior_close_ok.quality_flags


def test_latest_nav_state_never_confuses_missing_with_zero_or_stale():
    as_of = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    nav = _nav_observation()

    state = latest_nav_state([nav], as_of)
    assert state["status"] == DataStatus.OK
    assert state["nav"] == Decimal("123.4567")
    assert state["missing"] is False
    assert state["evidence_id"] == "ev:nav:1"
    assert "nav_not_realtime_price" in state["quality_flags"]

    missing = latest_nav_state([], as_of)
    assert missing["status"] == DataStatus.MISSING
    assert missing["nav"] is None
    assert missing["missing"] is True
    assert "no_nav_published_for_as_of" in missing["quality_flags"]
    assert "nav_not_realtime_price" in missing["quality_flags"]

    # A NAV that becomes available only after the cutoff is not visible.
    future_available = _nav_observation(
        available_at=datetime(2026, 12, 24, 23, 59, 59, tzinfo=IST),
        retrieved_at=datetime(2026, 12, 24, 20, 0, tzinfo=IST),
        evidence_id="ev:nav:future",
    )
    future_state = latest_nav_state([future_available], as_of)
    assert future_state["status"] == DataStatus.MISSING and future_state["nav"] is None

    stale = latest_nav_state([nav], as_of, max_age=timedelta(hours=1))
    assert stale["status"] == DataStatus.STALE
    assert stale["nav"] == Decimal("123.4567")
    assert "stale_nav" in stale["quality_flags"]

    invalid = latest_nav_state([_nav_observation(value=Decimal(0), evidence_id="ev:nav:zero")], as_of)
    assert invalid["status"] == DataStatus.MISSING
    assert invalid["nav"] is None
    assert invalid["missing"] is True
    assert "invalid_nav_value" in invalid["quality_flags"]

    # Later published NAV wins; earlier revisions remain in the caller's history.
    newer = _nav_observation(
        value=Decimal("125.0000"),
        period_end=datetime(2026, 12, 23, 23, 59, 59, 999999, tzinfo=IST),
        retrieved_at=datetime(2026, 12, 24, 9, 30, tzinfo=IST),
        evidence_id="ev:nav:newer",
    )
    newest_state = latest_nav_state([nav, newer], datetime(2026, 12, 25, 10, 0, tzinfo=UTC))
    assert newest_state["status"] == DataStatus.OK
    assert newest_state["nav"] == Decimal("125.0000")
    assert newest_state["evidence_id"] == "ev:nav:newer"

    assert parse_nav_observation_value("123.45678") == Decimal("123.4568")


def test_mark_tracker_stale_across_disconnect_and_reconnect():
    tracker = MarkTracker(stale_after=timedelta(minutes=15))
    t0 = datetime(2026, 12, 22, 9, 45, tzinfo=IST)
    first = tracker.on_tick("eq:NSE:INE001A01010", Decimal("101.50"), t0, evidence_id="ev:1")
    assert first.status == DataStatus.OK
    assert tracker.mark("eq:NSE:INE001A01010").price_inr == Decimal("101.50")

    disconnected_at = t0 + timedelta(minutes=5)
    tracker.on_disconnected(disconnected_at)
    after_disconnect = tracker.mark("eq:NSE:INE001A01010")
    assert after_disconnect.status == DataStatus.STALE
    assert "websocket_disconnected" in tracker.quality_flags("eq:NSE:INE001A01010")
    assert tracker.link_state == "disconnected"

    tracker.on_reconnecting(disconnected_at + timedelta(minutes=1))
    during_tick_at = disconnected_at + timedelta(minutes=2)
    during_tick = tracker.on_tick("eq:NSE:INE001A01010", Decimal("102.00"), during_tick_at, evidence_id="ev:2")
    assert during_tick.status == DataStatus.STALE
    assert "tick_during_reconnect" in tracker.quality_flags("eq:NSE:INE001A01010")
    assert tracker.mark("eq:NSE:INE001A01010").price_inr == Decimal("101.50")

    # Reconnect snapshot older than the disconnect is rejected as stale.
    stale_snapshot = PriceMark(
        instrument_id="eq:NSE:INE001A01010",
        price_inr=Decimal("102.50"),
        observed_at=disconnected_at,
        status=DataStatus.OK,
        evidence_id="ev:stale",
    )
    tracker.on_reconnected(disconnected_at + timedelta(minutes=3), [stale_snapshot])
    assert tracker.mark("eq:NSE:INE001A01010").status == DataStatus.STALE
    assert tracker.mark("eq:NSE:INE001A01010").evidence_id == "ev:1"
    assert "stale_snapshot_rejected" in tracker.quality_flags("eq:NSE:INE001A01010")

    # A fresh snapshot strictly after the disconnect replaces the stale mark.
    fresh_snapshot = PriceMark(
        instrument_id="eq:NSE:INE001A01010",
        price_inr=Decimal("103.00"),
        observed_at=disconnected_at + timedelta(minutes=4),
        status=DataStatus.OK,
        evidence_id="ev:fresh",
    )
    tracker.on_reconnected(disconnected_at + timedelta(minutes=5), [fresh_snapshot])
    fresh = tracker.mark("eq:NSE:INE001A01010")
    assert fresh.status == DataStatus.OK
    assert fresh.price_inr == Decimal("103.00")
    assert fresh.evidence_id == "ev:fresh"

    # Marks missing from a snapshot remain stale until explicitly refreshed.
    other = tracker.on_tick("eq:NSE:OTHER", Decimal(50), t0, evidence_id="ev:o")
    assert other.status == DataStatus.OK
    tracker.on_disconnected(disconnected_at)
    tracker.on_reconnected(
        disconnected_at + timedelta(minutes=6),
        [
            PriceMark(
                instrument_id="eq:NSE:INE001A01010",
                price_inr=Decimal("104.00"),
                observed_at=disconnected_at + timedelta(minutes=6),
                status=DataStatus.OK,
                evidence_id="ev:fresh2",
            )
        ],
    )
    assert tracker.mark("eq:NSE:INE001A01010").status == DataStatus.OK
    assert tracker.mark("eq:NSE:OTHER").status == DataStatus.STALE

    # apply_prices only classifies relative to as_of and never mutates stored marks.
    classified = tracker.apply_prices([fresh_snapshot], as_of=fresh_snapshot.observed_at + timedelta(hours=1))
    assert classified[0].status == DataStatus.STALE
    future = tracker.apply_prices(
        [
            PriceMark(
                instrument_id="eq:NSE:INE001A01010",
                price_inr=Decimal("103.00"),
                observed_at=disconnected_at + timedelta(minutes=7),
                status=DataStatus.OK,
                evidence_id="ev:future",
            )
        ],
        as_of=disconnected_at,
    )
    assert future[0].status == DataStatus.BLOCKED

    marks = tracker.marks(as_of=disconnected_at + timedelta(minutes=6))
    assert [mark.instrument_id for mark in marks] == ["eq:NSE:INE001A01010", "eq:NSE:OTHER"]
    assert tracker.mark("eq:NSE:UNKNOWN") is None
