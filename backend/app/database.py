"""SQLite engine, session factory and hardening PRAGMAs."""
from __future__ import annotations

import threading
from contextlib import contextmanager

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from . import config


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
SessionLocal: sessionmaker | None = None
_version_lock = threading.Lock()
_db_version = 0  # increments after every committed write; drives live UI refresh


def db_version() -> int:
    return _db_version


def _bump_version() -> None:
    global _db_version
    with _version_lock:
        _db_version += 1


def _on_connect(dbapi_conn, _record):
    # Extension loading is disabled; this is the default but we enforce it.
    try:
        dbapi_conn.enable_load_extension(False)
    except AttributeError:
        pass
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON")
    # Rollback-journal mode: after COMMIT the main file holds the full state,
    # which lets the integrity module hash a single file without false alarms.
    cur.execute("PRAGMA journal_mode = DELETE")
    cur.execute("PRAGMA synchronous = FULL")
    cur.execute("PRAGMA secure_delete = ON")
    cur.execute("PRAGMA busy_timeout = 15000")
    cur.execute("PRAGMA trusted_schema = OFF")
    cur.close()


def init_engine(url: str | None = None) -> Engine:
    global _engine, SessionLocal
    config.ensure_dirs()
    url = url or f"sqlite:///{config.DB_PATH}"
    _engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 15})
    event.listen(_engine, "connect", _on_connect)
    SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
    _install_session_hooks()
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        init_engine()
    return _engine  # type: ignore[return-value]


_hooks_installed = False


def _install_session_hooks() -> None:
    global _hooks_installed
    if _hooks_installed:
        return
    _hooks_installed = True
    from .services import integrity  # local import to avoid cycles

    @event.listens_for(Session, "after_flush")
    def _after_flush(session, _ctx):
        if session.new or session.dirty or session.deleted:
            session.info["wrote"] = True
            integrity.mark_dirty()

    @event.listens_for(Session, "after_commit")
    def _after_commit(session):
        if session.info.pop("wrote", False):
            _bump_version()
            integrity.seal_database_async()

    @event.listens_for(Session, "after_rollback")
    def _after_rollback(session):
        session.info.pop("wrote", None)


def get_db():
    if SessionLocal is None:
        init_engine()
    db = SessionLocal()  # type: ignore[misc]
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope():
    if SessionLocal is None:
        init_engine()
    db = SessionLocal()  # type: ignore[misc]
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
