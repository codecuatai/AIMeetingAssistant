"""Cấu hình và bảo mật cốt lõi của API; đọc và chuẩn hóa biến môi trường."""

from functools import lru_cache
import re

from typing import Annotated, Any, Callable, Literal

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, PydanticBaseSettingsSource, SettingsConfigDict
from ai_runtime import AiProfile, DEFAULT_ENV_FILE, load_environment, resolve_profile


class Settings(BaseSettings):
    """Định nghĩa settings cho thành phần này."""
    app_env: str = "local"
    ai_mode: Literal["local", "api_key", "auto"] = "auto"
    local_fallback: AiProfile | None = Field(default=None, repr=False, exclude=True)
    auto_merge_speakers: bool = Field(default=True, validation_alias="SPEAKER_AUTO_MERGE")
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
    max_upload_bytes: int = 450_000_000
    signed_url_ttl_seconds: int = 900
    evidence_quote_threshold: float = 0.85
    # Tóm tắt và hỏi đáp luôn hoạt động; cấu hình dưới đây chọn LLM thực thi.
    llm_provider: str = "ollama"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = Field(default="", repr=False)
    gemini_api_keys: Annotated[tuple[str, ...], NoDecode] = Field(default=(), repr=False)
    llm_model: str = "qwen3:4b-instruct"
    llm_request_timeout_seconds: float = Field(default=300, gt=0)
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
    realtime_asr_enabled: bool = True
    realtime_asr_model: str = "gemini-3.5-transcribe-live"
    realtime_asr_language: str = "vi-VN"
    realtime_asr_connect_timeout_seconds: float = Field(default=15, gt=0, le=60)
    realtime_asr_stop_timeout_seconds: float = Field(default=5, gt=0, le=30)
    realtime_asr_reconnect_seconds: float = Field(default=10, gt=0, le=60)
    realtime_asr_max_sessions: int = Field(default=4, ge=1, le=100)
    realtime_asr_rotation_seconds: float = Field(default=480, gt=0, le=540)
    realtime_speaker_diarization_enabled: bool = True
    realtime_speaker_embed_url: str = ""
    realtime_speaker_embed_timeout_seconds: float = Field(default=1.5, gt=0, le=10)
    voiceprint_match_threshold: float = Field(default=0.48, ge=0.0, le=1.0)
    voiceprint_match_margin: float = Field(default=0.08, ge=0.0, le=1.0)
    voice_collision_warning_threshold: float = Field(default=0.72, ge=0.0, le=1.0)
    embedding_dimension: int = 1536
    default_organization_slug: str = "local"
    default_organization_name: str = "Local organization"
    default_user_email: str = "owner@local.invalid"
    default_user_name: str = "Local Admin"
    public_registration_enabled: bool = False
    bootstrap_org_name: str = "Doanh nghiệp mặc định"
    bootstrap_admin_email: str = ""
    bootstrap_admin_password: str = Field(default="", repr=False)
    bootstrap_admin_name: str = "Quản trị viên"

    model_config = SettingsConfigDict(env_file=str(DEFAULT_ENV_FILE), env_file_encoding="utf-8", extra="ignore")

    @field_validator("gemini_api_keys", mode="before")
    @classmethod
    def parse_gemini_api_keys(cls, value: object) -> tuple[str, ...]:
        """Cho phép .env dùng key1,key2 thay vì bắt buộc JSON array."""
        if isinstance(value, str):
            return tuple(dict.fromkeys(part for part in re.split(r"[,;\s]+", value.strip()) if part))
        if isinstance(value, (tuple, list)):
            return tuple(dict.fromkeys(str(part).strip() for part in value if str(part).strip()))
        return ()

    @classmethod
    def settings_customise_sources(
        cls, settings_cls: type[BaseSettings], init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource, dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource | Callable[[], dict[str, Any]], ...]:
        """Cả API và worker chọn cùng profile; constructor vẫn cho phép tiêm stub khi test."""
        def selected_profile() -> dict[str, Any]:
            values = load_environment(getattr(dotenv_settings, "env_file", DEFAULT_ENV_FILE))
            if "ai_mode" in init_settings():
                values["AI_MODE"] = init_settings()["ai_mode"]
            selected = resolve_profile(values).as_settings()
            return {key: value for key, value in selected.items() if key in cls.model_fields}

        return init_settings, selected_profile, env_settings, dotenv_settings, file_secret_settings

    @property
    def web_origins(self) -> list[str]:
        """Tách danh sách origin được phép gọi API từ cấu hình CORS."""
        return [origin.strip() for origin in self.web_origin.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Trả về settings từ nguồn dữ liệu hiện hành."""
    return Settings()


settings = get_settings()
