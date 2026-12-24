from __future__ import annotations

import os
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from research_app.contracts import Horizon, PortfolioEntry, ResearchRequest
from research_app.db.backup import verify_roundtrip
from research_app.runtime.service import IntegratedService
from research_app.runtime.worker import run_worker_tick

_BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _alembic_cfg(url: str) -> Config:
    cfg = Config(str(_BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_BACKEND_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _db_url() -> str:
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL / DATABASE_URL not set")
    command.upgrade(_alembic_cfg(url), "head")
    return url


def test_portfolio_reversal_excludes_reversed_entry() -> None:
    pg_db_url = _db_url()
    svc = IntegratedService(pg_db_url)
    svc.ensure_initialized(seed_golden=True)
    try:
        pid = svc.create_portfolio("Reversal Test").id
        now = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)
        buy1 = svc.add_entry(
            pid,
            PortfolioEntry(
                instrument_id="EQ-A",
                kind="buy",
                quantity=Decimal(4),
                price_inr=Decimal("905.00"),
                fees_inr=Decimal("10.00"),
                executed_at=now,
            ),
            "rev-buy-1",
        )
        # Reverse buy1 by its persisted EntryResult.id
        svc.add_entry(
            pid,
            PortfolioEntry(
                instrument_id="EQ-A",
                kind="reversal",
                price_inr=Decimal("0.00"),
                fees_inr=Decimal("0.00"),
                executed_at=now,
                original_entry_id=buy1.id,
            ),
            "rev-1",
        )
        summary = svc.portfolio_summary(pid)
        assert summary.market_value_inr == Decimal("0.00")
        assert summary.cost_basis_inr == Decimal("0.00")
        assert summary.unrealized_pnl_inr == Decimal("0.00")
        assert summary.realized_pnl_inr == Decimal("0.00")
    finally:
        svc.close()


def test_backup_and_restore_roundtrip_isolated(tmp_path: Path) -> None:
    pg_db_url = _db_url()
    svc = IntegratedService(pg_db_url)
    svc.ensure_initialized(seed_golden=True)
    try:
        sid = svc.create_session("Backup Session", "backup-sess-1").id
        req = ResearchRequest(
            capital_inr=Decimal("5000.00"),
            horizon=Horizon(value=30, unit="calendar_day"),
            asset_types=["equity"],
            as_of=datetime(2026, 12, 21, 10, 0, tzinfo=UTC),
        )
        run = svc.enqueue_run(sid, req, "backup-run-1")
        while run_worker_tick(svc) > 0:
            pass
        report = svc.get_report(run.id, version=1)
        assert report is not None
        assert report.coverage["market_state"] in {
            "open",
            "pre_open",
            "closed",
            "weekend",
            "holiday",
            "data_unavailable",
        }
    finally:
        svc.close()

    # Create isolated target database on the same PostgreSQL server
    admin_url = pg_db_url.rsplit("/", 1)[0] + "/postgres"
    target_db = f"restore_verify_{uuid4().hex[:10]}"
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{target_db}"'))
    target_url = pg_db_url.rsplit("/", 1)[0] + f"/{target_db}"

    try:
        command.upgrade(_alembic_cfg(target_url), "head")

        res = verify_roundtrip(pg_db_url, target_url, tmp_path / "backup.json.gz")
        assert res["verified"] is True
        assert res["row_counts"]["research_runs"] >= 2
        assert res["row_counts"]["report_versions"] >= 2
    finally:
        with admin_engine.connect() as conn:
            conn.execute(text(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '{target_db}'"))
            conn.execute(text(f'DROP DATABASE IF EXISTS "{target_db}"'))
        admin_engine.dispose()
