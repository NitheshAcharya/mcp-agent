"""Supabase Auth JWT verification and current-user FastAPI dependency."""

from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import dataclass
from threading import Lock
from typing import Annotated, Any

import httpx
from fastapi import Depends, Header

from app.core.config import settings
from app.core.errors import AppError, UnauthorizedError

_TOKEN_CACHE_TTL_SECONDS = 30.0
_MAX_CACHE_ENTRIES = 512
_cache_lock = Lock()
_token_cache: dict[str, tuple[float, AuthenticatedUser]] = {}


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified Supabase authenticated user."""

    id: uuid.UUID
    email: str = ""
    full_name: str = ""
    avatar_url: str = ""


def clear_auth_cache() -> None:
    """Clear the in-memory token verification cache (mainly for tests)."""
    with _cache_lock:
        _token_cache.clear()


def _cache_key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_supabase_token(token: str) -> AuthenticatedUser:
    """Validate a Supabase access token via Supabase Auth and return the user."""
    cleaned = token.strip()
    if not cleaned:
        raise UnauthorizedError("Missing authentication token.")

    key = _cache_key(cleaned)
    now = time.monotonic()
    with _cache_lock:
        cached = _token_cache.get(key)
        if cached is not None:
            expires_at, user = cached
            if expires_at > now:
                return user
            _token_cache.pop(key, None)

    supabase_url = settings.supabase_url.strip().rstrip("/")
    api_key = settings.supabase_anon_key.strip() or settings.supabase_service_role_key.strip()
    if not supabase_url or not api_key:
        raise AppError(
            "Supabase authentication is not configured on the server.",
            code="auth_not_configured",
            status_code=503,
        )

    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(
                f"{supabase_url}/auth/v1/user",
                headers={
                    "Authorization": f"Bearer {cleaned}",
                    "apikey": api_key,
                },
            )
    except httpx.HTTPError as exc:
        raise AppError(
            "Unable to verify authentication token with Supabase.",
            code="auth_service_unavailable",
            status_code=503,
        ) from exc

    if resp.status_code in {401, 403}:
        raise UnauthorizedError("Invalid or expired authentication token.")
    if resp.status_code >= 400:
        raise UnauthorizedError("Authentication verification failed.")

    payload: Any = resp.json()
    if not isinstance(payload, dict) or not payload.get("id"):
        raise UnauthorizedError("Invalid authentication user payload.")

    try:
        user_id = uuid.UUID(str(payload["id"]))
    except ValueError as exc:
        raise UnauthorizedError("Invalid user identifier in token.") from exc

    metadata = payload.get("user_metadata")
    meta = metadata if isinstance(metadata, dict) else {}
    user = AuthenticatedUser(
        id=user_id,
        email=str(payload.get("email") or ""),
        full_name=str(meta.get("full_name") or meta.get("name") or meta.get("user_name") or ""),
        avatar_url=str(meta.get("avatar_url") or ""),
    )

    with _cache_lock:
        if len(_token_cache) >= _MAX_CACHE_ENTRIES:
            _token_cache.clear()
        _token_cache[key] = (now + _TOKEN_CACHE_TTL_SECONDS, user)

    return user


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
) -> AuthenticatedUser:
    """FastAPI dependency extracting and verifying the Bearer token."""
    if not authorization or not authorization.strip():
        raise UnauthorizedError("Authentication required. Provide a Bearer token.")

    scheme, _, token = authorization.strip().partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise UnauthorizedError("Authorization header must use Bearer token format.")

    return verify_supabase_token(token)


CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]
