"""Shared pytest fixtures using isolated in-memory SQLite databases."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.auth import AuthenticatedUser, get_current_user
from app.db.base import Base
from app.db.session import configure_database_for_testing, reset_database_engine
from app.main import create_app

TEST_USER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
TEST_USER = AuthenticatedUser(
    id=TEST_USER_ID,
    email="test-user@example.com",
    full_name="Test User",
)


@pytest.fixture()
def sqlite_engine() -> Generator[Engine, None, None]:
    """Create a fresh in-memory SQLite engine with foreign keys enabled."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()

    Base.metadata.create_all(bind=engine)
    configure_database_for_testing(engine)
    try:
        yield engine
    finally:
        reset_database_engine()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def db_session(sqlite_engine: Engine) -> Generator[Session, None, None]:
    """Yield a direct SQLAlchemy session for seeding and database assertions."""
    factory = sessionmaker(
        bind=sqlite_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(sqlite_engine: Engine) -> Generator[TestClient, None, None]:
    """Yield a FastAPI TestClient wired to the isolated SQLite test database."""
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: TEST_USER
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
