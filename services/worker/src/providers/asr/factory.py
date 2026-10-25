"""Adapter nhận dạng giọng nói; chọn adapter theo cấu hình runtime."""

from __future__ import annotations

from core.config import WorkerSettings
from infrastructure.storage import ObjectStore

from .openai_compatible import OpenAICompatibleAsrProvider
from .sidecar import SidecarAsrProvider


def build_asr_provider(settings: WorkerSettings, store: ObjectStore):
    """Tạo asr nhà cung cấp từ dữ liệu đầu vào."""
    if settings.asr_provider == "gemini":
        from .gemini import GeminiSpeechProvider

        return GeminiSpeechProvider(store=store, base_url=settings.asr_base_url,
                                    api_key=settings.asr_api_key, model=settings.asr_model,
                                    timeout=settings.diarization_timeout_seconds,
                                    api_keys=settings.gemini_api_keys)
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
