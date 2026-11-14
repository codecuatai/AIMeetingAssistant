"""Adapter nhận dạng giọng nói; chọn adapter theo cấu hình runtime."""

from __future__ import annotations

from dataclasses import replace

from core.config import WorkerSettings
from infrastructure.storage import ObjectStore

from .openai_compatible import OpenAICompatibleAsrProvider
from .sidecar import SidecarAsrProvider


def build_asr_provider(settings: WorkerSettings, store: ObjectStore):
    """Tạo asr nhà cung cấp từ dữ liệu đầu vào."""
    if settings.ai_mode == "auto" and settings.local_fallback is not None:
        from providers.auto import AutoProvider
        from providers.diarization.factory import build_diarization_provider

        primary = replace(settings, ai_mode="api_key", local_fallback=None)
        local = replace(settings, **settings.local_fallback.as_settings())
        shared = settings.asr_provider == settings.diarization_provider == "gemini"
        return AutoProvider(build_asr_provider(primary, store), {
            "transcribe": lambda: build_asr_provider(local, store),
            "diarize": lambda: build_diarization_provider(local, store),
        }, primary, local, store=store if shared else None)
    if settings.asr_provider == "gemini":
        from .gemini import GeminiSpeechProvider

        return GeminiSpeechProvider(store=store, base_url=settings.asr_base_url,
                                    api_key=settings.asr_api_key, model=settings.asr_model,
                                    timeout=settings.diarization_timeout_seconds,
                                    api_keys=settings.gemini_api_keys, language=settings.asr_language,
                                    chunk_seconds=settings.gemini_asr_chunk_seconds,
                                    redis_url=settings.redis_url, rpm=settings.gemini_asr_rpm,
                                    tpm=settings.gemini_asr_tpm)
    if settings.asr_provider in {"groq", "openai_compatible"}:
        base_url = settings.asr_base_url
        api_key = settings.asr_api_key
        model = settings.asr_model
        if settings.asr_provider == "groq":
            base_url = base_url or "https://api.groq.com/openai/v1"
            model = model or "whisper-large-v3-turbo"
        return OpenAICompatibleAsrProvider(
            base_url=base_url,
            api_key=api_key,
            model=model,
            language=settings.asr_language,
            max_file_bytes=settings.asr_max_file_bytes,
            store=store,
        )
    if settings.asr_provider in {"faster_whisper", "local_faster_whisper", "whisper_local"}:
        from .faster_whisper import FasterWhisperAsrProvider

        return FasterWhisperAsrProvider(
            model=settings.asr_model,
            model_dir=settings.asr_model_dir,
            language=settings.asr_language,
            device=settings.asr_device,
            compute_type=settings.asr_compute_type,
            beam_size=settings.asr_beam_size,
            store=store,
        )
    if settings.asr_provider == "sidecar":
        return SidecarAsrProvider(store)
    raise ValueError(f"Unsupported ASR provider in AI_MODE profile: {settings.asr_provider}")
