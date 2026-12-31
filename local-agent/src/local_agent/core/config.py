"""Local agent settings loaded from environment variables."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    log_level: str = "INFO"

    local_agent_host: str = "127.0.0.1"
    local_agent_port: int = 8765
    backend_api_url: str = "http://127.0.0.1:8000/api/v1"


settings = Settings()
