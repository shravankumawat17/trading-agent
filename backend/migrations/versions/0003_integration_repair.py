"""Add durable HTTP idempotency and stage artifact tables for PostgreSQL worker execution.

Revision ID: 0003_integration_repair
Revises: 0002_core_c1_c4
"""

from alembic import op

from research_app.db.schema_v3 import http_idempotency, stage_artifacts

revision = "0003_integration_repair"
down_revision = "0002_core_c1_c4"
branch_labels = None
depends_on = None

_NEW_TABLES = (http_idempotency, stage_artifacts)


def upgrade() -> None:
    bind = op.get_bind()
    for table in _NEW_TABLES:
        table.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    for table in reversed(_NEW_TABLES):
        table.drop(bind, checkfirst=True)
