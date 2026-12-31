"""Thread-safe in-memory TTL cache for MCP registry discovery results."""

import threading
import time
from collections import OrderedDict
from typing import Any


class DiscoveryCache:
    """Bounded, thread-safe in-memory cache with per-entry TTL expiration."""

    def __init__(self, ttl_seconds: int = 300, max_entries: int = 128) -> None:
        if ttl_seconds < 0:
            raise ValueError("ttl_seconds must be non-negative.")
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1.")
        self._ttl_seconds = ttl_seconds
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._entries: OrderedDict[str, tuple[float, Any]] = OrderedDict()

    @property
    def ttl_seconds(self) -> int:
        return self._ttl_seconds

    @property
    def max_entries(self) -> int:
        return self._max_entries

    def get(self, key: str) -> Any | None:
        """Return the cached value for ``key`` if present and unexpired, else ``None``."""
        if self._ttl_seconds == 0:
            return None
        now = time.monotonic()
        with self._lock:
            item = self._entries.get(key)
            if item is None:
                return None
            expires_at, value = item
            if now >= expires_at:
                del self._entries[key]
                return None
            self._entries.move_to_end(key)
            return list(value) if isinstance(value, list) else value

    def set(self, key: str, value: Any) -> None:
        """Store ``value`` under ``key`` with TTL, evicting expired or oldest entries."""
        if self._ttl_seconds == 0:
            return
        now = time.monotonic()
        expires_at = now + self._ttl_seconds
        stored_value = list(value) if isinstance(value, list) else value
        with self._lock:
            self._purge_expired_locked(now)
            if key in self._entries:
                self._entries.move_to_end(key)
            self._entries[key] = (expires_at, stored_value)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        """Remove all cached entries."""
        with self._lock:
            self._entries.clear()

    def _purge_expired_locked(self, now: float) -> None:
        expired_keys = [k for k, (exp, _) in self._entries.items() if now >= exp]
        for k in expired_keys:
            del self._entries[k]
