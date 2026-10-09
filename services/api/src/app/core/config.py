from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "local"
    app_name: str = "ai-meeting-assistant-api"
    log_level: str = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    web_origin: str = Field(
        default="http://localhost:3000",
        validation_alias=AliasChoices("WEB_ORIGINS", "WEB_ORIGIN"),
    )
    database_url: str = "postgresql+asyncpg://meeting:meeting@localhost:5432/meeting_assistant"
    redis_url: str = "redis://localhost:6379/0"
    s3_endpoint: str = "http://localhost:4566"
    s3_access_key: str = "test"
    s3_secret_key: str = "test"
    s3_bucket: str = "meeting-assets"
    s3_region: str = "us-east-1"
    jwt_secret: str = Field(default="replace-me-before-production", repr=False)
    jwt_issuer: str = "ai-meeting-assistant"
    max_upload_bytes: int = 209_715_200
    signed_url_ttl_seconds: int = 900
    evidence_quote_threshold: float = 0.85
    transcript_echo_similarity_threshold: float = 0.60
    echo_rms_correlation_threshold: float = 0.60

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def web_origins(self) -> list[str]:
        return [origin.strip() for origin in self.web_origin.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
