"""Lazy SQLAlchemy 2.0 engine and session management."""

from __future__ import annotations

import logging
from collections.abc import Generator
from pathlib import Path
from threading import Lock
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.errors import DatabaseConnectionError, DatabaseNotConfiguredError

logger = logging.getLogger(__name__)

_lock = Lock()
_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None
_engine_url: str | None = None
_testing_override: bool = False


def _is_sqlite_url(url: str) -> bool:
    return url.startswith(("sqlite:", "sqlite+"))


def _is_supavisor_transaction_pooler(url: str) -> bool:
    lowered = url.lower()
    return "pooler.supabase.com" in lowered or ":6543" in lowered


def _enable_sqlite_foreign_keys(engine: Engine) -> None:
    """Ensure SQLite enforces ON DELETE CASCADE / SET NULL / RESTRICT constraints."""

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()


def _build_engine(url: str) -> Engine:
    if _is_sqlite_url(url):
        if url.startswith("sqlite:///") and ":memory:" not in url:
            raw_path = url[len("sqlite:///") :].split("?")[0]
            if raw_path:
                Path(raw_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            url,
            echo=settings.db_echo,
            future=True,
        )
        _enable_sqlite_foreign_keys(engine)
        return engine

    connect_args: dict[str, Any] = {
        "connect_timeout": settings.db_connect_timeout,
    }
    if settings.db_disable_prepared_statements or _is_supavisor_transaction_pooler(url):
        # Required by psycopg3 when routing through PgBouncer / Supavisor transaction pooler.
        connect_args["prepare_threshold"] = None

    return create_engine(
        url,
        echo=settings.db_echo,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        connect_args=connect_args,
        future=True,
    )


def configure_database_for_testing(engine: Engine) -> None:
    """Inject an isolated engine (e.g., SQLite in pytest) without mutating env settings."""
    global _engine, _session_factory, _engine_url, _testing_override
    with _lock:
        _engine = engine
        _session_factory = sessionmaker(
            bind=engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
            class_=Session,
        )
        _engine_url = None
        _testing_override = True


def reset_database_engine() -> None:
    """Dispose the cached engine (unless externally injected) and clear session state."""
    global _engine, _session_factory, _engine_url, _testing_override
    with _lock:
        engine_to_dispose = None if _testing_override else _engine
        _engine = None
        _session_factory = None
        _engine_url = None
        _testing_override = False
    if engine_to_dispose is not None:
        engine_to_dispose.dispose()


def is_database_available_for_use() -> bool:
    """Return True if a testing engine is injected or DATABASE_URL is configured."""
    return _testing_override or settings.is_database_configured


def get_engine() -> Engine:
    """Return the lazily initialized SQLAlchemy Engine."""
    global _engine, _session_factory, _engine_url
    with _lock:
        if _testing_override and _engine is not None:
            return _engine

        url = settings.normalized_database_url
        if not url:
            raise DatabaseNotConfiguredError()

        if _engine is None or _engine_url != url:
            old_engine = _engine
            _engine = _build_engine(url)
            if _is_sqlite_url(url):
                import app.models.entities  # noqa: F401
                from app.db.base import Base
                from app.db.seed_catalog import seed_catalog_if_empty

                Base.metadata.create_all(bind=_engine)
                seed_catalog_if_empty(_engine)
            _session_factory = sessionmaker(
                bind=_engine,
                autoflush=False,
                autocommit=False,
                expire_on_commit=False,
                class_=Session,
            )
            _engine_url = url
            if old_engine is not None:
                old_engine.dispose()

        return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the sessionmaker bound to the active engine."""
    get_engine()
    if _session_factory is None:
        raise DatabaseNotConfiguredError()
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy Session."""
    if not is_database_available_for_use():
        raise DatabaseNotConfiguredError()

    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    except (OperationalError, InterfaceError) as exc:
        db.rollback()
        logger.error("Database connection error during request (%s).", type(exc).__name__)
        raise DatabaseConnectionError() from None
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_database_health() -> dict[str, str | bool]:
    """Safely probe database connectivity without leaking credentials or DSN details."""
    if not is_database_available_for_use():
        return {
            "configured": False,
            "status": "not_configured",
            "message": "Database connection URL is not configured.",
        }

    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {
            "configured": True,
            "status": "connected",
            "message": "Database connection verified.",
        }
    except DatabaseNotConfiguredError:
        return {
            "configured": False,
            "status": "not_configured",
            "message": "Database connection URL is not configured.",
        }
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("Database health check failed (%s).", type(exc).__name__)
        return {
            "configured": True,
            "status": "unavailable",
            "message": "Unable to reach the configured database.",
        }
