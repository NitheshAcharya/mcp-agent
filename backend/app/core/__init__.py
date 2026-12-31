"""Core backend configuration and shared runtime utilities."""

from app.core.config import Settings, settings
from app.core.errors import (
    AppError,
    BadRequestError,
    ConflictError,
    DatabaseConnectionError,
    DatabaseNotConfiguredError,
    MalformedModelResponseError,
    MalformedRegistryResponseError,
    ModelNotFoundError,
    ProviderAuthError,
    ProviderError,
    ProviderNotConfiguredError,
    ProviderNotFoundError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    RegistryTimeoutError,
    RegistryUnavailableError,
    ResourceNotFoundError,
)

__all__ = [
    "AppError",
    "BadRequestError",
    "ConflictError",
    "DatabaseConnectionError",
    "DatabaseNotConfiguredError",
    "MalformedModelResponseError",
    "MalformedRegistryResponseError",
    "ModelNotFoundError",
    "ProviderAuthError",
    "ProviderError",
    "ProviderNotConfiguredError",
    "ProviderNotFoundError",
    "ProviderTimeoutError",
    "ProviderUnavailableError",
    "RegistryTimeoutError",
    "RegistryUnavailableError",
    "ResourceNotFoundError",
    "Settings",
    "settings",
]
