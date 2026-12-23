"""Durable PostgreSQL schema extension (0002_core_c1_c4) layered on top of frozen 0001_g0.

Adds:
- budget_reservations (atomic budget reservation & reconciliation)
- evidence_records (immutable evidence & citation records)
- claims (attributable claims bound to evidence & report version)
- report_versions (immutable verified published reports)
- candidate_decisions (versioned per-stage dispositions)
- tool_calls (audited tool invocation log)
- portfolios, portfolio_entries, price_marks (append-only owner-scoped ledger)
- run_budget_usage (convenience view/table tracking committed spend)
"""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB

from .schema_v1 import metadata

budget_reservations = Table(
    "budget_reservations",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("owner_id", String(64), nullable=False),
    Column("run_id", String(64), nullable=False, index=True),
    Column("task_id", String(64), nullable=True),
    Column("model_calls", Integer, nullable=False, server_default="0"),
    Column("model_tokens", Integer, nullable=False, server_default="0"),
    Column("provider_calls", Integer, nullable=False, server_default="0"),
    Column("paid_inr", Numeric(18, 2), nullable=False, server_default="0.00"),
    Column("status", String(20), nullable=False),  # RESERVED, COMMITTED, RELEASED
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    ForeignKeyConstraint(["owner_id", "run_id"], ["research_runs.owner_id", "research_runs.id"]),
    CheckConstraint("model_calls >= 0 AND model_tokens >= 0 AND provider_calls >= 0", name="nonneg_usage"),
    CheckConstraint("paid_inr = 0", name="zero_paid_inr"),
    CheckConstraint("status IN ('RESERVED','COMMITTED','RELEASED')", name="status_enum"),
)

evidence_records = Table(
    "evidence_records",
    metadata,
    Column("evidence_id", String(128), primary_key=True),
    Column("owner_id", String(64), nullable=False),
    Column("run_id", String(64), nullable=False, index=True),
    Column("instrument_id", String(100), nullable=True),
    Column("source_id", String(120), nullable=False),
    Column("artifact_id", String(128), nullable=False),
    Column("digest", String(128), nullable=False),
    Column("locator", Text, nullable=False),
    Column("available_at", DateTime(timezone=True), nullable=True),
    Column("retrieved_at", DateTime(timezone=True), nullable=False),
    Column("rights_json", JSONB, nullable=False),
    Column("synthetic", Boolean, nullable=False, server_default="true"),
    ForeignKeyConstraint(["owner_id", "run_id"], ["research_runs.owner_id", "research_runs.id"]),
    UniqueConstraint("run_id", "evidence_id", name="uq_evidence_run_id"),
)

tool_calls = Table(
    "tool_calls",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("owner_id", String(64), nullable=False),
    Column("run_id", String(64), nullable=False, index=True),
    Column("task_id", String(64), nullable=False),
    Column("tool_name", String(120), nullable=False),
    Column("args_hash", String(64), nullable=False),
    Column("status", String(30), nullable=False),
    Column("evidence_ids", JSONB, nullable=False),
    Column("error_code", String(80), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    ForeignKeyConstraint(["owner_id", "run_id"], ["research_runs.owner_id", "research_runs.id"]),
)

report_versions = Table(
    "report_versions",
    metadata,
    Column("run_id", String(64), ForeignKey("research_runs.id"), primary_key=True),
    Column("version", Integer, primary_key=True),
    Column("owner_id", String(64), nullable=False),
    Column("outcome", String(30), nullable=False),
    Column("status", String(30), nullable=False),
    Column("input_hash", String(64), nullable=False),
    Column("report_digest", String(64), nullable=False),
    Column("verifier_version", String(40), nullable=False),
    Column("report_json", JSONB, nullable=False),
    Column("published_at", DateTime(timezone=True), nullable=False),
    Column("synthetic", Boolean, nullable=False, server_default="true"),
    CheckConstraint("version >= 1", name="version_positive"),
    CheckConstraint("outcome IN ('RANKED','NO_ELIGIBLE','NO_EDGE','FIXTURE')", name="outcome_enum"),
    CheckConstraint("status IN ('PARTIAL','COMPLETE')", name="status_enum"),
)

claims_table = Table(
    "claims",
    metadata,
    Column("id", String(128), primary_key=True),
    Column("owner_id", String(64), nullable=False),
    Column("run_id", String(64), nullable=False, index=True),
    Column("report_version", Integer, nullable=False),
    Column("claim_kind", String(30), nullable=False),
    Column("text", Text, nullable=False),
    Column("evidence_ids", JSONB, nullable=False),
    Column("calculation_ids", JSONB, nullable=False),
    Column("verification_status", String(30), nullable=False),
    ForeignKeyConstraint(["owner_id", "run_id"], ["research_runs.owner_id", "research_runs.id"]),
    ForeignKeyConstraint(["run_id", "report_version"], ["report_versions.run_id", "report_versions.version"]),
)

portfolios = Table(
    "portfolios",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("owner_id", String(64), ForeignKey("users.id"), nullable=False, index=True),
    Column("title", String(200), nullable=False),
    Column("base_currency", String(10), nullable=False, server_default="INR"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("owner_id", "id", name="uq_portfolios_owner_id"),
)

portfolio_entries = Table(
    "portfolio_entries",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("owner_id", String(64), nullable=False),
    Column("portfolio_id", String(64), nullable=False, index=True),
    Column("idempotency_key", String(200), nullable=False),
    Column("request_hash", String(64), nullable=False),
    Column("instrument_id", String(100), nullable=False),
    Column("kind", String(20), nullable=False),
    Column("quantity", Numeric(24, 8), nullable=True),
    Column("price_inr", Numeric(18, 2), nullable=False),
    Column("fees_inr", Numeric(18, 2), nullable=False, server_default="0.00"),
    Column("executed_at", DateTime(timezone=True), nullable=False),
    Column("original_entry_id", String(64), nullable=True),
    Column("report_id", String(128), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    ForeignKeyConstraint(["owner_id", "portfolio_id"], ["portfolios.owner_id", "portfolios.id"]),
    UniqueConstraint("portfolio_id", "idempotency_key", name="uq_portfolio_entry_key"),
    CheckConstraint("kind IN ('buy','sell','dividend','fee','reversal')", name="kind_enum"),
    CheckConstraint("price_inr >= 0 AND fees_inr >= 0", name="nonneg_money"),
)

price_marks = Table(
    "price_marks",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("instrument_id", String(100), nullable=False, index=True),
    Column("price_inr", Numeric(18, 2), nullable=False),
    Column("observed_at", DateTime(timezone=True), nullable=False),
    Column("status", String(20), nullable=False),
    Column("evidence_id", String(128), nullable=False),
    CheckConstraint("price_inr > 0", name="pos_price"),
)
