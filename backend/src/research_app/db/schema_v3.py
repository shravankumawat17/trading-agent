"""Integration repair schema extension (0003_integration_repair).

Adds:
- http_idempotency: durable HTTP mutation idempotency across API restarts
- stage_artifacts: durable PostgreSQL JSON artifacts passed between worker stages
  (so worker crash/restart between SNAPSHOT, SCREEN, and ALLOCATE loses zero work)
"""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Table
from sqlalchemy.dialects.postgresql import JSONB

from .schema_v1 import metadata

http_idempotency = Table(
    "http_idempotency",
    metadata,
    Column("scope", String(160), primary_key=True),
    Column("idempotency_key", String(200), primary_key=True),
    Column("request_hash", String(64), nullable=False),
    Column("resource_id", String(128), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

stage_artifacts = Table(
    "stage_artifacts",
    metadata,
    Column("run_id", String(64), ForeignKey("research_runs.id"), primary_key=True),
    Column("artifact_key", String(80), primary_key=True),
    Column("owner_id", String(64), nullable=False),
    Column("version", Integer, nullable=False, server_default="1"),
    Column("payload_json", JSONB, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
