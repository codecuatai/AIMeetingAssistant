from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


load_dotenv()


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


@dataclass(frozen=True, slots=True)
class WorkerSettings:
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
    asr_model: str = _env("ASR_MODEL", "small")
    asr_model_dir: str = _env("ASR_MODEL_DIR", "models/asr")
    asr_device: str = _env("ASR_DEVICE", "auto")
    asr_compute_type: str = _env("ASR_COMPUTE_TYPE", "int8")
    asr_beam_size: int = int(_env("ASR_BEAM_SIZE", "5"))
    asr_language: str = _env("ASR_LANGUAGE", "vi")
    asr_max_file_bytes: int = int(_env("ASR_MAX_FILE_BYTES", "24000000"))
    groq_api_key: str = _env("GROQ_API_KEY", "")
    diarization_provider: str = _env("DIARIZATION_PROVIDER", "energy")
    embedding_provider: str = _env("EMBEDDING_PROVIDER", "hashing")
    embedding_dimension: int = int(_env("EMBEDDING_DIMENSION", "1536"))
    translation_provider: str = _env("TRANSLATION_PROVIDER", "identity")
    llm_provider: str = _env("LLM_PROVIDER", "heuristic")
    llm_base_url: str = _env("LLM_BASE_URL", "https://api.openai.com/v1")
    llm_api_key: str = _env("LLM_API_KEY", "")
    llm_model: str = _env("LLM_MODEL", "gpt-4o-mini")
    gemini_api_key: str = _env("GEMINI_API_KEY", "")
    quote_threshold: float = float(_env("QUOTE_THRESHOLD", "0.85"))
    media_max_bytes: int = int(_env("MAX_MEDIA_BYTES", "209715200"))
    workspace_dir: str = _env("WORKER_WORKSPACE", "/tmp/meeting-worker")
    stage_delay_seconds: float = max(0.0, float(_env("WORKER_STAGE_DELAY_SECONDS", "0.0")))


settings = WorkerSettings()
