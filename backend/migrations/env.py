"""Alembic environment (SQLite, batch mode for ALTER TABLE support)."""
import sys
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, event, pool

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import models  # noqa: E402,F401
from app.database import Base  # noqa: E402

config = context.config
target_metadata = Base.metadata


def run_migrations_offline():
    context.configure(url=config.get_main_option("sqlalchemy.url"), target_metadata=target_metadata,
                      literal_binds=True, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    engine = engine_from_config(config.get_section(config.config_ini_section), prefix="sqlalchemy.",
                                poolclass=pool.NullPool)

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _):
        # Foreign keys MUST be off while batch migrations rebuild a table: dropping the old copy would
        # otherwise cascade ON DELETE to dependent rows (students, timetable links). Integrity is
        # checked explicitly after the migration instead.
        dbapi_conn.execute("PRAGMA foreign_keys = OFF")
        dbapi_conn.execute("PRAGMA journal_mode = DELETE")

    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
            broken = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
            if broken:
                raise RuntimeError(f"Migration aborted: {len(broken)} foreign-key violations (database unchanged)")


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
