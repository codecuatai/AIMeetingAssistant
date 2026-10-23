"""Cấu hình thực thi worker; đọc và chuẩn hóa biến môi trường."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


load_dotenv()


def _env(name: str, default: str) -> str:
    """Đọc biến môi trường và dùng giá trị mặc định khi biến rỗng."""
    return os.getenv(name, default)


def _optional_positive_int(name: str) -> int | None:
    value = os.getenv(name, "").strip()
    if not value:
        return None
    parsed = int(value)
    if parsed < 1:
        raise ValueError(f"{name} must be positive")
    return parsed


def _enabled(name: str, default: bool = True) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class WorkerSettings:
    """Định nghĩa worker settings cho thành phần này."""
    redis_url: str = _env("REDIS_URL", "redis://localhost:6379/0")
    database_url: str = _env("DATABASE_URL", "")
    s3_endpoint: str = _env("S3_ENDPOINT", "http://localhost:4566")
    s3_access_key: str = _env("S3_ACCESS_KEY", "test")
    s3_secret_key: str = _env("S3_SECRET_KEY", "test")
    s3_bucket: str = _env("S3_BUCKET", "meeting-assets")
    s3_region: str = _env("S3_REGION", "us-east-1")
    object_storage_backend: str = _env("WORKER_OBJECT_STORAGE_BACKEND", "s3")
    state_backend: str = _env("WORKER_STATE_BACKEND", "postgres")
    asr_provider: str = _env("ASR_PROVIDER", "faster_whisper")
    asr_base_url: str = _env("ASR_BASE_URL", "")
    asr_api_key: str = _env("ASR_API_KEY", "")
    asr_model: str = _env("ASR_MODEL", "large-v3-turbo")
    asr_model_dir: str = _env("ASR_MODEL_DIR", "models/asr")
    asr_device: str = _env("ASR_DEVICE", "auto")
    asr_compute_type: str = _env("ASR_COMPUTE_TYPE", "int8")
    asr_beam_size: int = int(_env("ASR_BEAM_SIZE", "5"))
    asr_language: str = _env("ASR_LANGUAGE", "vi")
    asr_max_file_bytes: int = int(_env("ASR_MAX_FILE_BYTES", "24000000"))
    groq_api_key: str = _env("GROQ_API_KEY", "")
    diarization_provider: str = _env("DIARIZATION_PROVIDER", "energy")
    nemotron_base_url: str = _env("NEMOTRON_BASE_URL", "http://host.docker.internal:8765")
    nemotron_api_key: str = _env("NEMOTRON_API_KEY", "")
    diarization_model: str = _env("DIARIZATION_MODEL", "pyannote/speaker-diarization-community-1")
    diarization_device: str = _env("DIARIZATION_DEVICE", "auto")
    diarization_num_speakers: int | None = _optional_positive_int("DIARIZATION_NUM_SPEAKERS")
    diarization_min_speakers: int | None = _optional_positive_int("DIARIZATION_MIN_SPEAKERS")
    diarization_max_speakers: int | None = _optional_positive_int("DIARIZATION_MAX_SPEAKERS")
    diarization_model_dir: str = _env("DIARIZATION_MODEL_DIR", "models/diarization")
    hf_token: str = _env("HF_TOKEN", "")
    enable_llm_features: bool = _enabled("ENABLE_LLM_FEATURES")
    embedding_provider: str = _env("EMBEDDING_PROVIDER", "hashing")
    embedding_dimension: int = int(_env("EMBEDDING_DIMENSION", "1536"))
    translation_provider: str = _env("TRANSLATION_PROVIDER", "identity")
    quote_threshold: float = float(_env("QUOTE_THRESHOLD", "0.85"))
    media_max_bytes: int = int(_env("MAX_MEDIA_BYTES", "209715200"))
    workspace_dir: str = _env("WORKER_WORKSPACE", "/tmp/meeting-worker")
    stage_delay_seconds: float = max(0.0, float(_env("WORKER_STAGE_DELAY_SECONDS", "0.0")))


settings = WorkerSettings()
