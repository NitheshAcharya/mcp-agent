"""In-memory session provider (replaces SQLAlchemy/Supabase database sessions)."""

from __future__ import annotations

from collections.abc import Callable, Generator

from app.storage.memory_store import MemorySession, get_memory_store

Session = MemorySession


def is_database_available_for_use() -> bool:
    """In-memory session storage is always available without external DB setup."""
    return True


def get_session_factory() -> Callable[[], MemorySession]:
    """Return a factory creating MemorySession handles bound to the active store."""
    store = get_memory_store()
    return lambda: MemorySession(store=store)


def get_db() -> Generator[MemorySession, None, None]:
    """FastAPI dependency yielding a session-isolated MemorySession."""
    session = MemorySession(store=get_memory_store())
    try:
        yield session
    finally:
        session.close()


def check_database_health() -> dict[str, str | bool]:
    """Report in-memory session store readiness (no persistent database)."""
    return {
        "configured": True,
        "status": "connected",
        "message": "In-memory session storage active (no persistent database).",
    }
