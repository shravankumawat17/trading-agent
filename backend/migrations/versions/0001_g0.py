"""Create the frozen G0 persistence and ownership schema.

Revision ID: 0001_g0
"""

from alembic import op

from research_app.db.schema_v1 import metadata

revision = "0001_g0"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    metadata.create_all(op.get_bind(), checkfirst=False)


def downgrade() -> None:
    metadata.drop_all(op.get_bind(), checkfirst=False)
