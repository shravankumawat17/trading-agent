"""Alembic migration entry point. Supply DATABASE_URL or TEST_DATABASE_URL using the caller's environment."""

import os

from alembic import context
from sqlalchemy import create_engine, pool

from research_app.db.schema import metadata

config = context.config
url = config.get_main_option("sqlalchemy.url") or os.getenv("DATABASE_URL")
if not url:
    raise RuntimeError("Set DATABASE_URL to the intended local PostgreSQL database.")

if context.is_offline_mode():
    context.configure(url=url, target_metadata=metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
