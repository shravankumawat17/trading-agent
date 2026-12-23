import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from research_app.db.repository import FoundationRepository


def test_postgres_foundation_migration_and_repository():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL required for live PostgreSQL integration")
    now = datetime.now(UTC)
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    engine = create_engine(url)
    assert {
        "users",
        "sessions",
        "research_runs",
        "run_events",
        "run_tasks",
        "task_dependencies",
        "task_attempts",
    } <= set(inspect(engine).get_table_names())
    engine.dispose()
    from uuid import uuid4

    user, other, session, run = (str(uuid4()) for _ in range(4))
    store = FoundationRepository(url)
    store.ensure_owner(user, now)
    store.ensure_owner(other, now)
    assert store.create_session(owner_id=user, session_id=session, title="test", now=now)["id"] == session
    created = store.create_run(
        owner_id=user,
        session_id=session,
        run_id=run,
        request={"capital_inr": "5000.00"},
        input_hash="a" * 64,
        cutoff=now,
        now=now,
    )
    assert created["status"] == "QUEUED" and created["stage"] == "ADMIT"
    assert store.get_run(other, run) is None
    assert store.list_sessions(other) == []
    assert store.list_sessions(user)[0]["id"] == session
    event = store.append_event(owner_id=user, run_id=run, event_type="ADMITTED", payload={}, now=now)
    assert event["seq"] == 1
    another = store.append_event(owner_id=user, run_id=run, event_type="CHECK", payload={"ok": True}, now=now)
    assert another["seq"] == 2
    assert [item["seq"] for item in store.events_after(user, run, after=1)] == [2]
    assert store.events_after(other, run) == []
    result = store.update_run(owner_id=user, run_id=run, status="RUNNING", stage="PLAN", expected_version=1, now=now)
    assert result["version"] == 2 and result["stage"] == "PLAN"
    assert (
        store.update_run(owner_id=user, run_id=run, status="COMPLETE", stage="PUBLISH", expected_version=1, now=now)
        is None
    )
    store.close()
    reloaded = FoundationRepository(url)
    assert reloaded.get_run(user, run)["status"] == "RUNNING"
    assert reloaded.get_run(user, run)["request"] == {"capital_inr": "5000.00"}
    reloaded.close()
