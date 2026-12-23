"""DATA-02/03/05/08: strict parsing, point-in-time facts, revisions, evidence and manual imports."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

import pytest

from research_app.contracts import DataStatus
from research_app.ingestion.artifacts import LocalArtifactStore, MemoryArtifactStore
from research_app.ingestion.candles import (
    candle_coverage_start,
    candle_period_end,
    parse_candle_interval,
    split_candle_range,
)
from research_app.ingestion.errors import MalformedPayloadError, RightsDeniedError
from research_app.ingestion.manual import ManualImportService
from research_app.ingestion.normalization import IST, sha256_hex
from research_app.ingestion.parsers import (
    parse_amfi_nav_text,
    parse_filings_csv,
    parse_financial_facts_csv,
    parse_series_csv,
    parse_upstox_candles,
    parse_upstox_corporate_actions,
    parse_upstox_income_statement,
    parse_upstox_key_ratios,
    parse_upstox_news,
    parse_upstox_quotes,
    validate_amfi_request_window,
)
from research_app.ingestion.pipeline import DataPipeline, build_evidence_bundle, replay_eligibility
from research_app.ingestion.rights import check_destination, rights_for


def _candle_json(rows: list, status: str = "success") -> bytes:
    return json.dumps({"status": status, "data": {"candles": rows}}, ensure_ascii=True).encode("utf-8")


def _valid_candle_rows() -> list[list[str]]:
    return [
        ["2026-12-17T00:00:00+05:30", "100.25", "102.50", "99.75", "101.50", "125000", "1000"],
        ["2026-12-18T00:00:00+05:30", "101.50", "103.00", "100.50", "102.25", "98000", "950"],
    ]


def test_candle_parser_normalizes_exact_decimals_and_period_end(retrieved_at):
    payload = _candle_json(_valid_candle_rows())
    parsed = parse_upstox_candles(
        payload,
        instrument_id="eq:NSE:INE001A01010",
        interval="days/1",
        source_url="https://api.upstox.com/v3/historical-candle/NSE_EQ%7CINE001A01010/days/1/2026-12-18/2026-12-17",
        retrieved_at=retrieved_at,
    )
    assert len(parsed.records) == 2
    assert parsed.quarantined == []
    first, second = parsed.records
    assert first.open == Decimal("100.25")
    assert first.high == Decimal("102.50")
    assert first.low == Decimal("99.75")
    assert first.close == Decimal("101.50")
    assert first.volume == Decimal(125000)
    assert first.open_interest == Decimal(1000)
    assert first.timestamp.isoformat() == "2026-12-17T00:00:00+05:30"
    assert first.period_end.date() == date(2026, 12, 17)
    assert first.period_end.tzinfo is IST
    assert first.period_end.hour == 23 and first.period_end.minute == 59
    assert first.source_locator == "data.candles[0]"
    assert second.source_locator == "data.candles[1]"

    observation = first.to_observation(
        evidence={
            "evidence_id": "ev:test",
            "source_id": "upstox",
            "source_url": first.source_url,
            "artifact_id": "sha256:" + "0" * 64,
            "digest": "0" * 64,
            "locator": first.source_locator,
            "instrument_id": first.instrument_id,
            "available_at": first.period_end,
            "retrieved_at": retrieved_at,
            "rights": rights_for("upstox"),
        }
    )
    assert observation.kind == "candle"
    assert observation.value == Decimal("101.50")
    assert observation.unit == "INR"
    assert observation.adjustment_basis == "raw"
    assert observation.available_at == first.period_end
    assert observation.provider_record_id == "days/1:2026-12-17T00:00:00+05:30"


def test_candle_parser_quarantines_malformed_and_bounds_errors(retrieved_at):
    rows = _valid_candle_rows() + [
        ["2026-12-18T00:00:00+05:30", "101", "103", "100", "102", "1", "0"],  # duplicate timestamp
        ["2026-12-16T00:00:00+05:30", "99", "101", "98", "100", "1", "0"],  # out of order
        ["2026-12-19T00:00:00+05:30", "100", "99", "98", "100", "1", "0"],  # high below open
        ["2026-12-20T00:00:00+05:30", "100", "101", "99", "100", "-1", "0"],  # negative volume
        ["2026-12-21T00:00:00+05:30", "0", "101", "99", "100", "1", "0"],  # non-positive price
        ["not-a-row"],
        ["2026-12-22T00:00:00+05:30", "100", "101", "99", "100"],  # too few fields
    ]
    parsed = parse_upstox_candles(
        _candle_json(rows),
        instrument_id="eq:NSE:INE001A01010",
        interval="days/1",
        source_url="https://api.upstox.com/v3/historical-candle/test",
        retrieved_at=retrieved_at,
    )
    assert len(parsed.records) == 2
    reasons = [item.reason_code for item in parsed.quarantined]
    assert "DUPLICATE_CANDLE_TIMESTAMP" in reasons
    assert "CANDLE_OUT_OF_ORDER" in reasons
    assert reasons.count("MALFORMED_CANDLE") >= 4
    assert all(item.fragment_digest for item in parsed.quarantined)

    with pytest.raises(MalformedPayloadError):
        parse_upstox_candles(
            _candle_json(_valid_candle_rows(), status="error"),
            instrument_id="eq:NSE:INE001A01010",
            interval="days/1",
            source_url="https://example.test",
            retrieved_at=retrieved_at,
        )
    with pytest.raises(MalformedPayloadError):
        parse_upstox_candles(
            b"not json",
            instrument_id="eq:NSE:INE001A01010",
            interval="days/1",
            source_url="https://example.test",
            retrieved_at=retrieved_at,
        )


def test_candle_interval_rules_and_chunking():
    assert parse_candle_interval("days/1").canonical == "days/1"
    assert parse_candle_interval("minutes/15").canonical == "minutes/15"
    assert parse_candle_interval("hours/5").canonical == "hours/5"
    assert parse_candle_interval("months/1").canonical == "months/1"
    for bad in ("days/2", "minutes/0", "minutes/301", "hours/6", "weeks/2", "seconds/1", "days"):
        with pytest.raises(ValueError):
            parse_candle_interval(bad)
    assert candle_coverage_start(parse_candle_interval("days/1")) == date(2000, 1, 1)
    assert candle_coverage_start(parse_candle_interval("minutes/5")) == date(2022, 1, 1)
    intraday_chunks = split_candle_range(parse_candle_interval("minutes/5"), date(2026, 1, 1), date(2026, 8, 1))
    assert len(intraday_chunks) >= 3
    assert intraday_chunks[0][0] == date(2026, 1, 1)
    assert intraday_chunks[-1][1] == date(2026, 8, 1)
    daily_chunks = split_candle_range(parse_candle_interval("days/1"), date(2005, 1, 1), date(2026, 1, 1))
    assert len(daily_chunks) == 3
    assert daily_chunks[0][0] == date(2005, 1, 1)
    assert daily_chunks[-1][1] == date(2026, 1, 1)
    for previous, current in pairwise(daily_chunks):
        assert current[0] == previous[1] + timedelta(days=1)
    assert candle_period_end(datetime(2026, 12, 18, 0, 0, tzinfo=IST), parse_candle_interval("days/1")).date() == date(
        2026, 12, 18
    )
    with pytest.raises(ValueError):
        split_candle_range(parse_candle_interval("days/1"), date(2026, 1, 2), date(2026, 1, 1))


def test_idempotent_ingestion_and_source_revision_evidence(retrieved_at):
    store = MemoryArtifactStore()
    pipeline = DataPipeline(store)
    raw = _candle_json(_valid_candle_rows())
    parsed = parse_upstox_candles(
        raw,
        instrument_id="eq:NSE:INE001A01010",
        interval="days/1",
        source_url="https://api.upstox.com/v3/historical-candle/test",
        retrieved_at=retrieved_at,
    )
    first = pipeline.ingest(
        source_id="upstox",
        capability="history",
        raw_content=raw,
        parsed=parsed,
        source_url="https://api.upstox.com/v3/historical-candle/test",
    )
    assert len(first.new_observations) == 2
    assert first.duplicates == 0
    assert first.artifact_id == "sha256:" + sha256_hex(raw)
    assert first.normalized_artifact_id.startswith("sha256:")

    second = pipeline.ingest(
        source_id="upstox",
        capability="history",
        raw_content=raw,
        parsed=parse_upstox_candles(
            raw,
            instrument_id="eq:NSE:INE001A01010",
            interval="days/1",
            source_url="https://api.upstox.com/v3/historical-candle/test",
            retrieved_at=retrieved_at,
        ),
        source_url="https://api.upstox.com/v3/historical-candle/test",
    )
    assert second.duplicates == 2
    assert second.new_observations == []
    assert second.revisions_created == 0
    assert len(pipeline.latest_observations()) == 2
    assert len(pipeline.revision_history()) == 2

    # Raw bytes are addressed by digest and locate back to the original row.
    observation = first.new_observations[0]
    evidence, resolved = pipeline.resolve_evidence(observation.evidence.evidence_id)
    assert resolved == raw
    assert evidence.digest == sha256_hex(raw)
    assert evidence.locator == "data.candles[0]"
    assert evidence.artifact_id == first.artifact_id
    assert evidence.rights == rights_for("upstox")

    bundle = build_evidence_bundle(pipeline=pipeline, as_of=retrieved_at, capability="history")
    assert len(bundle) == 2
    assert bundle[0]["locator"] in {"data.candles[0]", "data.candles[1]"}
    assert bundle[0]["digest"] == sha256_hex(raw)

    # A changed source value for the same logical candle creates revision 2, not an overwrite.
    changed_rows = _valid_candle_rows()
    changed_rows[0][4] = "101.75"
    changed_raw = _candle_json(changed_rows)
    changed_retrieved = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    changed = pipeline.ingest(
        source_id="upstox",
        capability="history",
        raw_content=changed_raw,
        parsed=parse_upstox_candles(
            changed_raw,
            instrument_id="eq:NSE:INE001A01010",
            interval="days/1",
            source_url="https://api.upstox.com/v3/historical-candle/test",
            retrieved_at=changed_retrieved,
        ),
        source_url="https://api.upstox.com/v3/historical-candle/test",
    )
    assert changed.new_observations[0].revision == 2
    assert "SOURCE_REVISION_CHANGED" in changed.new_observations[0].quality_flags
    assert len(pipeline.revision_history()) == 3
    as_of_first = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    snapshot_first = pipeline.build_snapshot(as_of_first).snapshot
    assert all(obs.revision == 1 for obs in snapshot_first.observations)
    snapshot_latest = pipeline.build_snapshot(changed_retrieved).snapshot
    revised = [
        obs for obs in snapshot_latest.observations if obs.provider_record_id == "days/1:2026-12-17T00:00:00+05:30"
    ]
    assert len(revised) == 1
    assert revised[0].revision == 2
    assert revised[0].value == Decimal("101.75")
    # Snapshot digest is deterministic for the same cutoff.
    again = pipeline.build_snapshot(changed_retrieved).snapshot
    assert again.snapshot_id == snapshot_latest.snapshot_id
    assert again.digest == snapshot_latest.digest
    report = pipeline.coverage_report(as_of=changed_retrieved)
    assert report["by_capability"] == {"history": 2}
    assert report["revisioned_facts"] >= 1


def test_income_statement_scope_scale_publication_and_point_in_time(retrieved_at):
    payload = json.dumps(
        {
            "status": "success",
            "data": {
                "income_statement": [
                    {
                        "period": "Mar 2025",
                        "statement_scope": "consolidated",
                        "unit": "INR",
                        "scale": "crore",
                        "revenue": "1234.50",
                        "net_profit": "210.25",
                        "published_at": "2025-05-15T10:00:00+05:30",
                    },
                    {
                        "period": "Mar 2024",
                        "statement_scope": "standalone",
                        "revenue": "1000",
                        "eps": "12.5",
                    },
                ]
            },
        }
    ).encode("utf-8")
    parsed = parse_upstox_income_statement(
        payload,
        instrument_id="eq:NSE:INE001A01010",
        source_url="https://api.upstox.com/v2/fundamentals/INE001A01010/income-statement",
        retrieved_at=retrieved_at,
    )
    assert len(parsed.records) == 4
    by_key = {(record.provider_record_id, record.metric): record for record in parsed.records}
    revenue = by_key[("Mar 2025:revenue:consolidated", "revenue")]
    assert revenue.value == Decimal("1234.50")
    assert revenue.unit == "INR"
    assert revenue.scale == "crore"
    assert revenue.statement_scope == "consolidated"
    assert revenue.published_at == datetime(2025, 5, 15, 10, 0, tzinfo=IST)
    assert revenue.period_start == datetime(2024, 4, 1, 0, 0, tzinfo=IST)
    assert revenue.period_end.date() == date(2025, 3, 31)
    assert "PUBLICATION_TIME_UNKNOWN" not in revenue.quality_flags

    unpublished = by_key[("Mar 2024:revenue:standalone", "revenue")]
    assert unpublished.published_at is None
    assert unpublished.observed_at == retrieved_at
    assert "PUBLICATION_TIME_UNKNOWN" in unpublished.quality_flags
    assert unpublished.statement_scope == "standalone"

    snapshot_result_before = pipeline_snapshot_for_parsed(parsed, retrieved_at, datetime(2025, 5, 1, tzinfo=UTC))
    snapshot_before = snapshot_result_before.snapshot
    assert snapshot_before.observations == []
    assert {"available_after_as_of", "availability_unknown"} <= set(snapshot_result_before.excluded.values())

    snapshot_after = pipeline_snapshot_for_parsed(parsed, retrieved_at, datetime(2026, 12, 22, 12, tzinfo=UTC)).snapshot
    assert len(snapshot_after.observations) == 2
    assert all(obs.available_at is not None for obs in snapshot_after.observations)
    assert all("PUBLICATION_TIME_UNKNOWN" not in obs.quality_flags for obs in snapshot_after.observations)

    snapshot_with_unknown = pipeline_snapshot_for_parsed(
        parsed,
        retrieved_at,
        datetime(2026, 12, 22, 12, tzinfo=UTC),
        include_unknown_availability=True,
    ).snapshot
    assert len(snapshot_with_unknown.observations) == 4
    assert any(obs.available_at is None for obs in snapshot_with_unknown.observations)

    # Missing publication time is visible and never inferred.
    obs_unknown = unpublished.to_observation(
        evidence={
            "evidence_id": "ev:u",
            "source_id": "upstox",
            "source_url": "https://example.test",
            "artifact_id": "sha256:" + "1" * 64,
            "digest": "1" * 64,
            "locator": unpublished.source_locator,
            "instrument_id": unpublished.instrument_id,
            "available_at": None,
            "retrieved_at": retrieved_at,
            "rights": rights_for("upstox"),
        }
    )
    assert obs_unknown.available_at is None
    assert obs_unknown.status == DataStatus.PARTIAL
    ok, reason = replay_eligibility(obs_unknown, datetime(2026, 12, 22, 12, tzinfo=UTC))
    assert not ok and reason == "availability_unknown"


def pipeline_snapshot_for_parsed(parsed, retrieved_at, as_of, *, include_unknown_availability=False):
    pipeline = DataPipeline(MemoryArtifactStore())
    pipeline.ingest(
        source_id="upstox",
        capability="fundamentals",
        raw_content=b"fundamental-fixture",
        parsed=parsed,
        source_url="https://api.upstox.com/v2/fundamentals/INE001A01010/income-statement",
    )
    return pipeline.build_snapshot(as_of, include_unknown_availability=include_unknown_availability)


def test_key_ratios_corporate_actions_and_news_parsing(retrieved_at):
    ratios_payload = {
        "status": "success",
        "data": {
            "key_ratios": [
                {
                    "period": "current",
                    "statement_scope": "consolidated",
                    "pe_ratio": "20.5",
                    "roe": "15%",
                }
            ]
        },
    }
    ratios = parse_upstox_key_ratios(
        json.dumps(ratios_payload).encode(),
        instrument_id="eq:NSE:INE001A01010",
        source_url="https://api.upstox.com/v2/fundamentals/INE001A01010/key-ratios",
        retrieved_at=retrieved_at,
    )
    assert len(ratios.records) == 2
    ratio_map = {record.metric: record for record in ratios.records}
    assert ratio_map["pe_ratio"].unit == "ratio"
    assert ratio_map["pe_ratio"].value == Decimal("20.5")
    assert ratio_map["roe"].unit == "percent"
    assert ratio_map["roe"].value == Decimal(15)
    assert "CURRENT_SNAPSHOT_NO_AS_OF" in ratio_map["pe_ratio"].quality_flags
    assert "PERIOD_UNKNOWN_CURRENT_SNAPSHOT" in ratio_map["pe_ratio"].quality_flags
    assert ratio_map["pe_ratio"].period_end == retrieved_at
    assert ratio_map["pe_ratio"].published_at is None

    actions_payload = {
        "status": "success",
        "data": {
            "corporate_actions": [
                {
                    "name": "Dividend",
                    "action_type": "dividend",
                    "ex_date": "2025-06-10",
                    "announcement_date": "2025-05-20",
                    "record_date": "2025-06-11",
                    "amount": "5.5",
                    "amount_unit": "INR",
                },
                {"name": "Bonus", "ex_date": "2025-07-01"},
                {"ex_date": "2025-08-01"},
            ]
        },
    }
    actions = parse_upstox_corporate_actions(
        actions_payload,
        instrument_id="eq:NSE:INE001A01010",
        source_url="https://api.upstox.com/v2/fundamentals/INE001A01010/corporate-actions",
        retrieved_at=retrieved_at,
    )
    assert len(actions.records) == 2
    dividend, bonus = actions.records
    assert dividend.amount == Decimal("5.5")
    assert dividend.ex_date.date() == date(2025, 6, 10)
    assert dividend.ex_date.tzinfo is IST and dividend.ex_date.hour == 23
    assert "EX_DATE_DATE_ONLY_END_OF_DAY_IST" in dividend.quality_flags
    assert "ANNOUNCEMENT_DATE_DATE_ONLY_END_OF_DAY_IST" in dividend.quality_flags
    assert bonus.announcement_date is None
    assert "PUBLICATION_TIME_UNKNOWN" in bonus.quality_flags
    assert actions.quarantined[0].reason_code == "MISSING_ACTION_NAME"

    news_payload = {
        "status": "success",
        "data": {
            "news": [
                {
                    "headline": "Alpha announces results",
                    "summary": "Short synthetic summary.",
                    "published_at": "2026-12-22T08:30:00+05:30",
                    "instrument_keys": ["NSE_EQ|INE001A01010"],
                    "article_link": "https://example.test/news/1",
                },
                {
                    "headline": "Alpha announces results",
                    "published_at": "2026-12-22T08:30:00+05:30",
                    "instrument_keys": ["NSE_EQ|INE001A01010"],
                    "article_link": "https://example.test/news/1",
                },
                {
                    "headline": "Unknown key news",
                    "published_at": "2026-12-22T08:30:00+05:30",
                    "instrument_keys": ["NSE_EQ|UNKNOWN"],
                },
            ]
        },
    }
    news = parse_upstox_news(
        news_payload,
        source_url="https://api.upstox.com/v2/news",
        retrieved_at=retrieved_at,
        instrument_id_by_key={"NSE_EQ|INE001A01010": "eq:NSE:INE001A01010"},
    )
    assert len(news.records) == 2
    assert news.records[0].duplicate_group == news.records[1].duplicate_group
    assert "DUPLICATE_NEWS_ITEM" in news.records[1].quality_flags
    assert news.quarantined[0].reason_code == "UNKNOWN_NEWS_INSTRUMENT_KEY"
    assert news.records[0].published_at == datetime(2026, 12, 22, 8, 30, tzinfo=IST)


def test_quotes_parser_validates_and_quarantines(retrieved_at):
    payload = {
        "status": "success",
        "data": {
            "NSE_EQ|INE001A01010": {
                "last_price": "101.25",
                "timestamp": "2026-12-22T09:59:00+05:30",
                "volume": "5000",
                "ohlc": {"open": "100", "high": "102", "low": "99", "close": "98"},
            },
            "NSE_EQ|INE002A01018": {"last_price": "0"},
            "NSE_EQ|UNMAPPED": {"last_price": "10"},
            "NSE_EQ|INE003A01011": "not-an-object",
        },
    }
    parsed = parse_upstox_quotes(
        payload,
        instrument_id_by_key={
            "NSE_EQ|INE001A01010": "eq:NSE:INE001A01010",
            "NSE_EQ|INE002A01018": "eq:BSE:INE002A01018",
        },
        source_url="https://api.upstox.com/v2/market-quote/quotes",
        retrieved_at=retrieved_at,
    )
    assert len(parsed.records) == 1
    quote = parsed.records[0]
    assert quote.last_price == Decimal("101.25")
    assert quote.open == Decimal(100)
    assert quote.close == Decimal(98)
    assert quote.observed_at == datetime(2026, 12, 22, 9, 59, tzinfo=IST)
    reasons = {item.reason_code for item in parsed.quarantined}
    assert {"MALFORMED_QUOTE", "UNKNOWN_QUOTE_KEY", "MALFORMED_QUOTE_ROW"} <= reasons


def test_amfi_nav_parser_and_manual_import_service(retrieved_at):
    amfi_text = (
        ";Scheme Code;Scheme Name;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Net Asset Value;Repurchase Price;Sale Price;Date\n"
        ";100001;Sample Equity Fund - Direct Growth;INF000000001;INF000000002;123.4567;;;22-Dec-2026\n"
        ";100002;Sample Commodity Fund - Regular IDCW;INF000000003;-;N.A.;;;22-Dec-2026\n"
        ";999999;Unknown Scheme;-;-;50.00;;;22-Dec-2026\n"
        ";100001;Bad ISIN Fund;BADISIN;-;10.00;;;22-Dec-2026"
    )
    parsed = parse_amfi_nav_text(
        amfi_text,
        retrieved_at=retrieved_at,
        source_url="https://www.amfiindia.com/spages/NAVAll.txt",
        instrument_id_by_scheme={
            "100001": "mf:100001:DIRECT:GROWTH",
            "100002": "mf:100002:REGULAR:IDCW",
        },
    )
    assert len(parsed.records) == 1
    nav = parsed.records[0]
    assert nav.instrument_id == "mf:100001:DIRECT:GROWTH"
    assert nav.scheme_code == "100001"
    assert nav.plan == "direct"
    assert nav.option == "growth"
    assert nav.nav == Decimal("123.4567")
    assert nav.nav_date.date() == date(2026, 12, 22)
    assert nav.nav_date.hour == 23
    assert nav.isins == ["INF000000001", "INF000000002"]
    assert "NAV_DATE_ONLY_END_OF_DAY_IST" in nav.quality_flags
    assert "NAV_NOT_REALTIME_PRICE" in nav.quality_flags
    assert {"INVALID_NAV_VALUE", "UNKNOWN_SCHEME", "INVALID_ISIN"} == {item.reason_code for item in parsed.quarantined}
    with pytest.raises(MalformedPayloadError):
        parse_amfi_nav_text("no header here", retrieved_at=retrieved_at, source_url="https://example.test")
    validate_amfi_request_window(date(2026, 1, 1), date(2026, 3, 31))
    with pytest.raises(ValueError):
        validate_amfi_request_window(date(2026, 1, 1), date(2026, 4, 2))

    pipeline = DataPipeline(MemoryArtifactStore())
    service = ManualImportService(pipeline)
    result = service.import_amfi_nav(
        amfi_text,
        retrieved_at=retrieved_at,
        source_url="https://www.amfiindia.com/spages/NAVAll.txt",
        instrument_id_by_scheme={"100001": "mf:100001:DIRECT:GROWTH"},
    )
    assert result.source_id == "amfi"
    assert result.capability == "nav"
    assert len(result.observations) == 1
    assert result.observations[0].kind == "nav"
    assert result.quarantined
    with pytest.raises(RightsDeniedError):
        service.import_amfi_nav(
            amfi_text,
            retrieved_at=retrieved_at,
            source_url="https://www.amfiindia.com/spages/NAVAll.txt",
            instrument_id_by_scheme={"100001": "mf:100001:DIRECT:GROWTH"},
            rights=rights_for("upstox"),
        )


def test_financial_facts_and_filings_manual_imports(retrieved_at):
    facts_csv = (
        "instrument_id,metric,value,unit,scale,statement_scope,period_start,period_end,published_at,observed_at,url\n"
        "eq:NSE:INE001A01010,revenue,1234.5,crore,,consolidated,2024-04-01,2025-03-31,2025-05-15T10:00:00+05:30,,https://example.test/filing/1\n"
        "eq:NSE:INE001A01010,net_profit,210.25,INR,,standalone,,2025-03-31,,2026-12-22T10:00:00Z,https://example.test/filing/2\n"
        "eq:NSE:INE001A01010,revenue,,INR,,consolidated,,2025-03-31,,2026-12-22T10:00:00Z,\n"
        "eq:NSE:INE001A01010,revenue,10,furlong,,consolidated,,2025-03-31,,2026-12-22T10:00:00Z,"
    )
    facts = parse_financial_facts_csv(
        facts_csv,
        source_url="https://example.test/fallback",
        retrieved_at=retrieved_at,
    )
    assert len(facts.records) == 2
    first, second = facts.records
    assert first.unit == "INR" and first.scale == "crore"
    assert first.value == Decimal("1234.5")
    assert first.statement_scope == "consolidated"
    assert first.published_at == datetime(2025, 5, 15, 10, 0, tzinfo=IST)
    assert first.period_end.date() == date(2025, 3, 31)
    assert first.source_locator == "csv:row:2"
    assert second.published_at is None
    assert "PUBLICATION_TIME_UNKNOWN" in second.quality_flags
    assert second.observed_at == datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
    reasons = [item.reason_code for item in facts.quarantined]
    assert reasons.count("MISSING_VALUE") == 1
    assert "INVALID_UNIT" in reasons

    filings_csv = (
        "instrument_id,filing_type,title,published_at,url\n"
        "eq:NSE:INE001A01010,results,Q3 results,2026-01-20T16:00:00+05:30,https://example.test/f1\n"
        "eq:NSE:INE001A01010,board,Board meeting,,https://example.test/f2\n"
        ",results,No instrument,2026-01-20T16:00:00+05:30,\n"
        "eq:NSE:INE001A01010,results,Bad date,not-a-date,"
    )
    filings = parse_filings_csv(filings_csv, source_url="https://example.test/filings", retrieved_at=retrieved_at)
    assert len(filings.records) == 2
    assert filings.records[0].published_at == datetime(2026, 1, 20, 16, 0, tzinfo=IST)
    assert filings.records[1].published_at is None
    assert "PUBLICATION_TIME_UNKNOWN" in filings.records[1].quality_flags
    assert {item.reason_code for item in filings.quarantined} == {"UNKNOWN_INSTRUMENT", "INVALID_PUBLISHED_AT"}
    with pytest.raises(MalformedPayloadError):
        parse_filings_csv("instrument_id,title\nx,y", source_url="https://example.test", retrieved_at=retrieved_at)

    pipeline = DataPipeline(MemoryArtifactStore())
    service = ManualImportService(pipeline)
    filing_result = service.import_filings(
        filings_csv,
        retrieved_at=retrieved_at,
        source_url="https://example.test/filings",
    )
    assert len(filing_result.observations) == 2
    assert filing_result.observations[0].kind == "filing"
    assert filing_result.observations[0].available_at == datetime(2026, 1, 20, 16, 0, tzinfo=IST)
    fact_result = service.import_financial_facts(
        facts_csv,
        retrieved_at=retrieved_at,
        source_url="https://example.test/fallback",
    )
    assert len(fact_result.observations) == 2
    assert fact_result.observations[0].kind == "fundamental"
    assert fact_result.observations[0].scale == "crore"

    # Raw bytes resolve for the owner even when local-model use is not yet entitled.
    filing_evidence, filing_raw = pipeline.resolve_evidence(filing_result.observations[0].evidence.evidence_id)
    assert filing_raw == filings_csv.encode("utf-8")
    assert filing_evidence.digest == sha256_hex(filings_csv.encode("utf-8"))
    assert filing_evidence.locator == "csv:row:2"
    with pytest.raises(PermissionError):
        pipeline.resolve_evidence(filing_result.observations[0].evidence.evidence_id, destination="local_model")
    with pytest.raises(PermissionError):
        pipeline.resolve_evidence(filing_result.observations[0].evidence.evidence_id, destination="export")


def test_manual_series_import_groups_capabilities_and_rejects_investable_ids(retrieved_at):
    series_csv = (
        "series_id,capability,value,unit,scale,currency,period_start,period_end,released_at,observed_at,vintage,source_id,url\n"
        "macro:CPI:INFLATION,macro,5.2,percent,,INR,2026-11-01,2026-11-30,2026-12-12T17:30:00+05:30,,2026-12,owner_attested,https://example.test/cpi\n"
        "benchmark:NIFTY50:PRICE,benchmark,25000.5,index,,INR,2026-12-21,2026-12-21,2026-12-21T15:30:00+05:30,,,owner_attested,https://example.test/nifty\n"
        "reference:GOLD:SPOT,commodity_reference,62000,INR,,INR,,2026-12-21,,2026-12-22T10:00:00Z,,owner_attested,https://example.test/gold\n"
        "eq:NSE:INE001A01010,macro,100,INR,,INR,,2026-12-21,,,2026-12-22T10:00:00Z,owner_attested,\n"
        "macro:BAD,commodity_reference,100,INR,,INR,,2026-12-21,,,2026-12-22T10:00:00Z,owner_attested,"
    )
    parsed = parse_series_csv(series_csv, source_url="https://example.test/series", retrieved_at=retrieved_at)
    assert len(parsed.records) == 3
    assert {record.capability for record in parsed.records} == {"macro", "benchmark", "commodity_reference"}
    assert {item.reason_code for item in parsed.quarantined} == {"INVALID_SERIES_ID_PREFIX"}
    macro_record = next(record for record in parsed.records if record.capability == "macro")
    assert macro_record.unit == "percent"
    assert macro_record.value == Decimal("5.2")
    assert macro_record.vintage == "2026-12"
    assert macro_record.released_at == datetime(2026, 12, 12, 17, 30, tzinfo=IST)
    unreleased = next(record for record in parsed.records if record.capability == "commodity_reference")
    assert unreleased.released_at is None
    assert "RELEASE_TIME_UNKNOWN" in unreleased.quality_flags

    pipeline = DataPipeline(MemoryArtifactStore())
    service = ManualImportService(pipeline)
    result = service.import_series(
        series_csv,
        retrieved_at=retrieved_at,
        source_url="https://example.test/series",
    )
    assert len(result.observations) == 3
    assert {obs.kind for obs in result.observations} == {"macro", "benchmark", "commodity_reference"}
    assert all(not obs.instrument_id.startswith("eq:") for obs in result.observations)
    # An import claiming one capability quarantines rows of other capabilities.
    constrained = service.import_series(
        "series_id,capability,value,unit,period_end,released_at\nmacro:X,macro,1,index,2026-12-21,2026-12-21T15:30:00+05:30\nbenchmark:Y,benchmark,2,index,2026-12-21,2026-12-21T15:30:00+05:30\n",
        retrieved_at=retrieved_at,
        source_url="https://example.test/series",
        capability="macro",
    )
    assert len(constrained.observations) == 1
    assert constrained.quarantined[0].reason_code == "CAPABILITY_MISMATCH"


def test_artifact_store_digest_and_rights_intersection(tmp_path: Path, retrieved_at):
    store = LocalArtifactStore(tmp_path / "artifacts")
    rights = rights_for("upstox")
    content = b'{"synthetic":true}'
    artifact_id = store.put(content, rights)
    assert artifact_id == "sha256:" + sha256_hex(content)
    assert store.exists(artifact_id)
    assert store.get(artifact_id, "local_model") == content
    assert store.get(artifact_id, "owner_display") == content
    with pytest.raises(PermissionError):
        store.get(artifact_id, "hosted_model")
    with pytest.raises(PermissionError):
        store.get(artifact_id, "export")
    with pytest.raises(KeyError):
        store.get("sha256:" + "f" * 64, "local_model")

    narrowed = rights_for("upstox").model_copy(update={"local_model": False, "owner_display": False})
    assert store.put(content, narrowed) == artifact_id
    assert store.rights_of(artifact_id).local_model is False
    with pytest.raises(PermissionError):
        store.get(artifact_id, "local_model")
    with pytest.raises(PermissionError):
        store.put(b"blocked", rights.model_copy(update={"local_storage": False}))
    with pytest.raises(RightsDeniedError):
        check_destination(rights, "hosted_model")


def test_pipeline_cancellation_before_storage():
    from research_app.ingestion.errors import CancelledIngestionError

    pipeline = DataPipeline(MemoryArtifactStore())
    parsed = parse_upstox_candles(
        _candle_json(_valid_candle_rows()),
        instrument_id="eq:NSE:INE001A01010",
        interval="days/1",
        source_url="https://example.test/history",
        retrieved_at=datetime(2026, 12, 22, 10, tzinfo=UTC),
    )
    with pytest.raises(CancelledIngestionError):
        pipeline.ingest(
            source_id="upstox",
            capability="history",
            raw_content=b"abc",
            parsed=parsed,
            source_url="https://example.test/history",
            cancel_check=lambda: True,
        )
    assert pipeline.latest_observations() == []
