"""Cấu hình và bảo mật cốt lõi của API; đọc và chuẩn hóa biến môi trường."""

from functools import lru_cache

from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Định nghĩa settings cho thành phần này."""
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
    persistence_backend: Literal["memory", "postgres"] = "memory"
    object_storage_backend: Literal["memory", "s3"] = "memory"
    s3_endpoint: str = "http://localhost:4566"
    s3_public_endpoint: str | None = None
    s3_access_key: str = "test"
    s3_secret_key: str = "test"
    s3_bucket: str = "meeting-assets"
    s3_region: str = "us-east-1"
    jwt_secret: str = Field(default="replace-me-before-production-32-chars-secret", repr=False)
    jwt_issuer: str = "ai-meeting-assistant"
    max_upload_bytes: int = 209_715_200
    signed_url_ttl_seconds: int = 900
    evidence_quote_threshold: float = 0.85
    enable_llm_features: bool = True
    diarization_provider: str = "energy"
    transcript_echo_similarity_threshold: float = 0.60
    echo_rms_correlation_threshold: float = 0.60
    asr_provider: str = "faster_whisper"
    asr_base_url: str = "https://api.groq.com/openai/v1"
    asr_api_key: str = Field(default="", repr=False)
    asr_model: str = "large-v3-turbo"
    asr_model_dir: str = "models/asr"
    asr_device: str = "auto"
    asr_compute_type: str = "int8"
    asr_beam_size: int = 5
    asr_language: str = "vi"
    groq_api_key: str = Field(default="", repr=False)
    embedding_dimension: int = 1536
    default_organization_slug: str = "local"
    default_organization_name: str = "Local organization"
    default_user_email: str = "owner@local.invalid"
    default_user_name: str = "Local Owner"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def web_origins(self) -> list[str]:
        """Tách danh sách origin được phép gọi API từ cấu hình CORS."""
        return [origin.strip() for origin in self.web_origin.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Trả về settings từ nguồn dữ liệu hiện hành."""
    return Settings()


settings = get_settings()
