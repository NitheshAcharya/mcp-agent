"""Domain and infrastructure exceptions mapped to safe HTTP responses."""

from typing import Any


class AppError(Exception):
    """Base application exception carrying a stable machine-readable error code."""

    def __init__(
        self,
        message: str,
        code: str = "app_error",
        status_code: int = 500,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class DatabaseNotConfiguredError(AppError):
    """Raised when a DB-backed operation is invoked without DATABASE_URL configured."""

    def __init__(
        self,
        message: str = "Database connection URL is not configured.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="database_not_configured",
            status_code=503,
            details=details,
        )


class DatabaseConnectionError(AppError):
    """Raised when the configured database cannot be reached or loses connection."""

    def __init__(
        self,
        message: str = "Database is currently unavailable.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="database_unavailable",
            status_code=503,
            details=details,
        )


class ResourceNotFoundError(AppError):
    """Raised when a requested domain resource does not exist."""

    def __init__(
        self,
        message: str = "Requested resource was not found.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="not_found",
            status_code=404,
            details=details,
        )


class ConflictError(AppError):
    """Raised when a write violates a uniqueness or relational constraint."""

    def __init__(
        self,
        message: str = "Operation conflicts with existing data.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="conflict",
            status_code=409,
            details=details,
        )


class BadRequestError(AppError):
    """Raised when client-supplied parameters or payloads are invalid."""

    def __init__(
        self,
        message: str = "Invalid request.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="bad_request",
            status_code=400,
            details=details,
        )


class UnauthorizedError(AppError):
    """Raised when authentication credentials are missing, invalid, or expired."""

    def __init__(
        self,
        message: str = "Authentication required.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="unauthorized",
            status_code=401,
            details=details,
        )


class ProviderNotFoundError(AppError):
    """Raised when a requested AI provider identifier is unknown."""

    def __init__(
        self,
        message: str = "Requested AI provider was not found.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="provider_not_found",
            status_code=400,
            details=details,
        )


class ProviderNotConfiguredError(AppError):
    """Raised when an AI provider lacks required configuration such as an API key."""

    def __init__(
        self,
        message: str = "AI provider is not configured.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="provider_not_configured",
            status_code=503,
            details=details,
        )


class ProviderUnavailableError(AppError):
    """Raised when an AI provider cannot be reached."""

    def __init__(
        self,
        message: str = "AI provider is currently unavailable.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="provider_unavailable",
            status_code=503,
            details=details,
        )


class ProviderAuthError(AppError):
    """Raised when upstream AI provider authentication fails."""

    def __init__(
        self,
        message: str = "AI provider authentication failed.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="provider_auth_error",
            status_code=502,
            details=details,
        )


class ProviderTimeoutError(AppError):
    """Raised when an AI provider request exceeds its timeout."""

    def __init__(
        self,
        message: str = "AI provider request timed out.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="provider_timeout",
            status_code=504,
            details=details,
        )


class ModelNotFoundError(AppError):
    """Raised when the requested model is not available from the AI provider."""

    def __init__(
        self,
        message: str = "Requested AI model was not found.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="model_not_found",
            status_code=404,
            details=details,
        )


class MalformedModelResponseError(AppError):
    """Raised when an AI provider returns an invalid or empty response payload."""

    def __init__(
        self,
        message: str = "AI provider returned a malformed response.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="malformed_model_response",
            status_code=502,
            details=details,
        )


class ProviderError(AppError):
    """Raised for unexpected upstream AI provider failures."""

    def __init__(
        self,
        message: str = "AI provider request failed.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="provider_error",
            status_code=502,
            details=details,
        )


class RegistryUnavailableError(AppError):
    """Raised when the MCP Registry cannot be reached or returns an unavailable status."""

    def __init__(
        self,
        message: str = "MCP registry is currently unavailable.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="registry_unavailable",
            status_code=503,
            details=details,
        )


class RegistryTimeoutError(AppError):
    """Raised when an MCP Registry request exceeds its timeout."""

    def __init__(
        self,
        message: str = "MCP registry request timed out.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="registry_timeout",
            status_code=504,
            details=details,
        )


class MalformedRegistryResponseError(AppError):
    """Raised when the MCP Registry returns an invalid or unexpected payload."""

    def __init__(
        self,
        message: str = "MCP registry returned a malformed response.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="malformed_registry_response",
            status_code=502,
            details=details,
        )
