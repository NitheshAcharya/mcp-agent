"""Shared Pydantic schemas for API responses and errors."""

from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    """Machine-readable error payload nested inside ErrorResponse."""

    code: str
    message: str
    details: dict[str, Any] | list[dict[str, Any]] | None = None


class ErrorResponse(BaseModel):
    """Standard error envelope returned across all API error handlers."""

    error: ErrorDetail
