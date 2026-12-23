"""Create CORE C1-C4 durable execution, evidence, report, and portfolio tables.

Revision ID: 0002_core_c1_c4
Revises: 0001_g0
"""

from alembic import op

from research_app.db.schema_v2 import (
    budget_reservations,
    claims_table,
    evidence_records,
    portfolio_entries,
    portfolios,
    price_marks,
    report_versions,
    tool_calls,
)

revision = "0002_core_c1_c4"
down_revision = "0001_g0"
branch_labels = None
depends_on = None

_NEW_TABLES = (
    budget_reservations,
    evidence_records,
    tool_calls,
    report_versions,
    claims_table,
    portfolios,
    portfolio_entries,
    price_marks,
)


def upgrade() -> None:
    bind = op.get_bind()
    for table in _NEW_TABLES:
        table.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    for table in reversed(_NEW_TABLES):
        table.drop(bind, checkfirst=True)
