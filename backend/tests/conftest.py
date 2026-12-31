"""Shared pytest fixtures using isolated in-memory session storage."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.storage.memory_store import MemorySession, active_session_id, reset_memory_store


@pytest.fixture(autouse=True)
def isolated_memory_store() -> Generator[None, None, None]:
    """Reset the in-memory store before and after every test."""
    reset_memory_store(seed_catalog=True)
    token = active_session_id.set("test-session")
    try:
        yield
    finally:
        active_session_id.reset(token)
        reset_memory_store(seed_catalog=True)


@pytest.fixture()
def db_session() -> Generator[MemorySession, None, None]:
    """Yield an in-memory session handle for seeding and store assertions."""
    session = MemorySession(session_id="test-session")
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    """Yield a FastAPI TestClient wired to the isolated in-memory store."""
    app = create_app()
    with TestClient(app, headers={"X-Session-Id": "test-session"}) as test_client:
        yield test_client
