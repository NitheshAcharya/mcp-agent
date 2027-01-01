"""Application configuration loaded from environment variables."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ROOT_DIR = _BACKEND_DIR.parent
_ENV_FILES = (_ROOT_DIR / ".env", _BACKEND_DIR / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Universal MCP Agent API"
    app_version: str = "0.1.0"
    app_env: str = "development"
    log_level: str = "INFO"

    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    cors_origin_regex: str = r"https://([a-zA-Z0-9-]+\.)*vercel\.app"

    # Supabase PostgreSQL (no authentication in Version 1)
    supabase_url: str = ""
    supabase_anon_key: str = Field(default="", repr=False)
    supabase_service_role_key: str = Field(default="", repr=False)
    database_url: str = Field(default="", repr=False)

    # Database connection pool and runtime tuning
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_connect_timeout: int = 5
    db_echo: bool = False
    db_disable_prepared_statements: bool = False

    # Default local device identifier used for single-machine installations (V1)
    default_device_id: str = "local-dev"

    # AI Providers (local Ollama and cloud OpenAI, Groq, Google Gemini)
    ai_default_provider: str = "ollama"
    ai_request_timeout_seconds: float = 60.0
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_default_model: str = "qwen2.5-coder:7b"
    groq_api_key: str = Field(default="", repr=False)
    groq_default_model: str = "llama-3.3-70b-versatile"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    gemini_api_key: str = Field(default="", repr=False)
    gemini_default_model: str = "gemini-2.5-flash"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    openai_api_key: str = Field(default="", repr=False)
    openai_default_model: str = "gpt-4o-mini"
    openai_base_url: str = ""

    # Official MCP Registry discovery (public metadata API, no secrets)
    mcp_registry_base_url: str = "https://registry.modelcontextprotocol.io"
    mcp_registry_timeout_seconds: float = 10.0
    mcp_registry_cache_ttl_seconds: int = 300
    mcp_registry_max_pages: int = 2
    mcp_registry_page_limit: int = 30

    # Local Agent WebSocket authentication (Phase 7)
    local_agent_token: str = Field(default="", repr=False)
    local_agent_heartbeat_interval_seconds: float = 15.0

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def cors_origin_regex_value(self) -> str | None:
        pattern = self.cors_origin_regex.strip()
        return pattern or None

    @property
    def normalized_database_url(self) -> str:
        """Return a SQLAlchemy-compatible database URL without mutating raw config."""
        raw = self.database_url.strip()
        if not raw:
            return ""
        if raw.startswith("postgres://"):
            return "postgresql+psycopg://" + raw[len("postgres://") :]
        if raw.startswith("postgresql://"):
            return "postgresql+psycopg://" + raw[len("postgresql://") :]
        return raw

    @property
    def is_database_configured(self) -> bool:
        return bool(self.normalized_database_url)

    @property
    def effective_groq_api_key(self) -> str:
        """Return GROQ_API_KEY or reuse a legacy OpenAI configuration pointed at Groq."""
        if self.groq_api_key.strip():
            return self.groq_api_key.strip()
        if "groq.com" in self.openai_base_url.lower() or self.ai_default_provider.strip().lower() == "groq":
            return self.openai_api_key.strip()
        return ""

    @property
    def is_groq_configured(self) -> bool:
        return bool(self.effective_groq_api_key)

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def is_openai_configured(self) -> bool:
        return bool(self.openai_api_key.strip())

    @property
    def is_local_agent_auth_configured(self) -> bool:
        return bool(self.local_agent_token.strip())

    def __repr__(self) -> str:
        db_state = "<configured>" if self.is_database_configured else "<unset>"
        anon_state = "<configured>" if self.supabase_anon_key else "<unset>"
        service_state = "<configured>" if self.supabase_service_role_key else "<unset>"
        groq_state = "<configured>" if self.is_groq_configured else "<unset>"
        gemini_state = "<configured>" if self.is_gemini_configured else "<unset>"
        openai_state = "<configured>" if self.is_openai_configured else "<unset>"
        agent_token_state = "<configured>" if self.is_local_agent_auth_configured else "<unset>"
        return (
            f"Settings(app_name={self.app_name!r}, app_env={self.app_env!r}, "
            f"backend_host={self.backend_host!r}, backend_port={self.backend_port!r}, "
            f"api_v1_prefix={self.api_v1_prefix!r}, database_url={db_state}, "
            f"supabase_anon_key={anon_state}, supabase_service_role_key={service_state}, "
            f"default_device_id={self.default_device_id!r}, "
            f"ai_default_provider={self.ai_default_provider!r}, "
            f"groq_api_key={groq_state}, gemini_api_key={gemini_state}, "
            f"openai_api_key={openai_state}, "
            f"local_agent_token={agent_token_state})"
        )


settings = Settings()
