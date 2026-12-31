"""Local agent settings loaded from root and local-agent environment files."""

from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_LOCAL_AGENT_DIR = Path(__file__).resolve().parents[3]
_ROOT_DIR = _LOCAL_AGENT_DIR.parent
# Later entries override earlier entries, so local-agent/.env overrides root .env.
_ENV_FILES = (_ROOT_DIR / ".env", _LOCAL_AGENT_DIR / ".env")

TargetClient = Literal["claude_desktop", "cursor", "vscode"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_env: str = "development"
    log_level: str = "INFO"

    backend_api_url: str = "http://127.0.0.1:8000/api/v1"
    backend_ws_url: str = ""

    agent_id: str = "local-dev-agent"
    agent_name: str = "Local Development Agent"
    agent_version: str = "0.1.0"
    agent_token: str = Field(
        default="",
        repr=False,
        validation_alias=AliasChoices("LOCAL_AGENT_TOKEN", "AGENT_TOKEN"),
    )

    heartbeat_interval_seconds: float = 15.0
    reconnect_base_delay_seconds: float = 2.0
    reconnect_max_delay_seconds: float = 30.0
    execution_timeout_seconds: float = 120.0
    mcp_health_check_interval_seconds: float = 60.0
    mcp_connect_timeout_seconds: float = 15.0

    install_base_dir: str = ""
    config_backup_dir: str = ""
    default_target_client: TargetClient = "vscode"

    allow_npm_install: bool = True
    allow_pypi_install: bool = True
    allow_docker_pull: bool = True
    allowed_npm_scopes: str = ""

    @property
    def ws_endpoint_url(self) -> str:
        """Return explicit backend_ws_url or derive ws(s)://.../agents/ws from backend_api_url."""
        explicit = self.backend_ws_url.strip()
        if explicit:
            return explicit

        parsed = urlsplit(self.backend_api_url.strip())
        scheme_map = {
            "http": "ws",
            "https": "wss",
            "ws": "ws",
            "wss": "wss",
        }
        ws_scheme = scheme_map.get(parsed.scheme.lower())
        if not ws_scheme or not parsed.netloc:
            raise ValueError(
                f"Cannot derive WebSocket URL from BACKEND_API_URL={self.backend_api_url!r}."
            )
        base_path = parsed.path.rstrip("/")
        if base_path.endswith("/agents/ws"):
            ws_path = base_path
        else:
            ws_path = f"{base_path}/agents/ws"
        return urlunsplit((ws_scheme, parsed.netloc, ws_path, "", ""))

    @property
    def resolved_install_base_dir(self) -> Path:
        if self.install_base_dir.strip():
            return Path(self.install_base_dir.strip()).expanduser()
        return Path.home() / ".universal-mcp-agent" / "servers"

    @property
    def resolved_config_backup_dir(self) -> Path:
        if self.config_backup_dir.strip():
            return Path(self.config_backup_dir.strip()).expanduser()
        return Path.home() / ".universal-mcp-agent" / "backups"

    @property
    def allowed_npm_scopes_list(self) -> list[str]:
        return [scope.strip() for scope in self.allowed_npm_scopes.split(",") if scope.strip()]

    @property
    def is_agent_token_configured(self) -> bool:
        return bool(self.agent_token.strip())

    def __repr__(self) -> str:
        token_state = "<configured>" if self.is_agent_token_configured else "<unset>"
        return (
            f"Settings(app_env={self.app_env!r}, log_level={self.log_level!r}, "
            f"backend_api_url={self.backend_api_url!r}, "
            f"ws_endpoint_url={self.ws_endpoint_url!r}, "
            f"agent_id={self.agent_id!r}, agent_name={self.agent_name!r}, "
            f"agent_version={self.agent_version!r}, agent_token={token_state}, "
            f"default_target_client={self.default_target_client!r}, "
            f"allow_npm_install={self.allow_npm_install!r}, "
            f"allow_pypi_install={self.allow_pypi_install!r}, "
            f"allow_docker_pull={self.allow_docker_pull!r})"
        )

    def __str__(self) -> str:
        return self.__repr__()


settings = Settings()
