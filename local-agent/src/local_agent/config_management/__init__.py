"""Safe reading, backup, validation, and writing of local MCP config files."""

from .client_adapters import (
    ClaudeDesktopConfigAdapter,
    CursorConfigAdapter,
    MCPClientConfigAdapter,
    VSCodeConfigAdapter,
    build_server_entry,
    derive_server_entry_key,
    get_client_adapter,
    validate_config_schema,
)
from .credentials import (
    KEYRING_SERVICE_PREFIX,
    CredentialStatus,
    CredentialStore,
    CredentialStoreError,
    get_missing_secret_names,
)
from .manager import (
    ConfigManager,
    ConfigOperationResult,
    ConfigStatus,
)

__all__ = [
    "KEYRING_SERVICE_PREFIX",
    "ClaudeDesktopConfigAdapter",
    "ConfigManager",
    "ConfigOperationResult",
    "ConfigStatus",
    "CredentialStatus",
    "CredentialStore",
    "CredentialStoreError",
    "CursorConfigAdapter",
    "MCPClientConfigAdapter",
    "VSCodeConfigAdapter",
    "build_server_entry",
    "derive_server_entry_key",
    "get_client_adapter",
    "get_missing_secret_names",
    "validate_config_schema",
]
