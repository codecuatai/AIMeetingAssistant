"""Cấu hình thực thi worker; đọc và chuẩn hóa biến môi trường."""

from __future__ import annotations

from dataclasses import MISSING, dataclass, field, fields

from ai_runtime import AiProfile, load_environment, load_profile


def _env(name: str, default: str) -> str:
    """Đọc cấu hình ngoài AI từ biến tiến trình và .env ở root."""
    return load_environment().get(name, default)


@dataclass(frozen=True, slots=True, init=False)
class WorkerSettings(AiProfile):
    """Định nghĩa worker settings cho thành phần này."""
    redis_url: str = field(default_factory=lambda: _env("REDIS_URL", "redis://localhost:6379/0"))
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", ""))
    s3_endpoint: str = field(default_factory=lambda: _env("S3_ENDPOINT", "http://localhost:4566"))
    s3_access_key: str = field(default_factory=lambda: _env("S3_ACCESS_KEY", "test"), repr=False)
    s3_secret_key: str = field(default_factory=lambda: _env("S3_SECRET_KEY", "test"), repr=False)
    s3_bucket: str = field(default_factory=lambda: _env("S3_BUCKET", "meeting-assets"))
    s3_region: str = field(default_factory=lambda: _env("S3_REGION", "us-east-1"))
    object_storage_backend: str = field(default_factory=lambda: _env("WORKER_OBJECT_STORAGE_BACKEND", "s3"))
    state_backend: str = field(default_factory=lambda: _env("WORKER_STATE_BACKEND", "postgres"))
    embedding_provider: str = field(default_factory=lambda: _env("EMBEDDING_PROVIDER", "hashing"))
    embedding_dimension: int = field(default_factory=lambda: int(_env("EMBEDDING_DIMENSION", "1536")))
    translation_provider: str = field(default_factory=lambda: _env("TRANSLATION_PROVIDER", "identity"))
    quote_threshold: float = field(default_factory=lambda: float(_env("QUOTE_THRESHOLD", "0.85")))
    discussion_summary_v2_enabled: bool = field(default_factory=lambda: _env("DISCUSSION_SUMMARY_V2_ENABLED", "true").lower() in {"1", "true", "yes"})
    discussion_max_window_chars: int = field(default_factory=lambda: max(1000, int(_env("DISCUSSION_MAX_WINDOW_CHARS", "6000"))))
    media_max_bytes: int = field(default_factory=lambda: int(_env("MAX_MEDIA_BYTES", "450000000")))
    workspace_dir: str = field(default_factory=lambda: _env("WORKER_WORKSPACE", "/tmp/meeting-worker"))
    stage_delay_seconds: float = field(default_factory=lambda: max(0.0, float(_env("WORKER_STAGE_DELAY_SECONDS", "0.0"))))
    auto_merge_speakers: bool = field(default_factory=lambda: _env("SPEAKER_AUTO_MERGE", "true").lower() in {"1", "true", "yes"})
    acoustic_verify_speakers: bool = field(default_factory=lambda: _env("SPEAKER_ACOUSTIC_VERIFY", "true").lower() in {"1", "true", "yes"})
    acoustic_model_dir: str = field(default_factory=lambda: _env("DIARIZATION_LOCAL_MODEL_DIR", "models/diarization"))
    voice_identification_enabled: bool = field(default_factory=lambda: _env("VOICE_IDENTIFICATION_ENABLED", "true").lower() in {"1", "true", "yes"})
    voice_match_threshold: float = field(default_factory=lambda: float(_env("VOICE_MATCH_THRESHOLD", "0.48")))
    voice_match_margin: float = field(default_factory=lambda: float(_env("VOICE_MATCH_MARGIN", "0.08")))
    gemini_asr_chunk_seconds: int = field(default_factory=lambda: int(_env("GEMINI_ASR_CHUNK_SECONDS", "120")))
    gemini_asr_rpm: int = field(default_factory=lambda: int(_env("GEMINI_ASR_RPM", "3")))
    gemini_asr_tpm: int = field(default_factory=lambda: int(_env("GEMINI_ASR_TPM", "10000")))

    def __init__(self, **overrides) -> None:
        """Chụp một profile lúc khởi tạo; constructor cho phép tiêm adapter giả trong test."""
        selected = load_profile().as_settings()
        names = {item.name for item in fields(self)}
        unknown = set(overrides) - names
        if unknown:
            raise TypeError(f"Unknown worker settings: {', '.join(sorted(unknown))}")
        for item in fields(self):
            if item.name in overrides:
                value = overrides[item.name]
            elif item.name in selected:
                value = selected[item.name]
            elif item.default_factory is not MISSING:
                value = item.default_factory()
            else:
                value = item.default
            object.__setattr__(self, item.name, value)


settings = WorkerSettings()
