"""Adapter xác định người nói; chọn adapter theo cấu hình runtime."""

from dataclasses import replace

from core.config import WorkerSettings
from infrastructure.storage import ObjectStore

from .energy import EnergyDiarizationProvider
from .nemotron import NemotronDiarizationProvider


def build_diarization_provider(settings: WorkerSettings, store: ObjectStore):
    """Tạo diarization nhà cung cấp từ dữ liệu đầu vào."""
    if settings.ai_mode == "auto" and settings.local_fallback is not None:
        from providers.auto import AutoProvider

        primary = replace(settings, ai_mode="api_key", local_fallback=None)
        local = replace(settings, **settings.local_fallback.as_settings())
        return AutoProvider(build_diarization_provider(primary, store), {
            "diarize": lambda: build_diarization_provider(local, store),
        }, primary, local)
    if settings.diarization_provider == "gemini":
        from providers.asr.gemini import GeminiSpeechProvider

        return GeminiSpeechProvider(store=store, base_url=settings.diarization_base_url,
                                    api_key=settings.diarization_api_key,
                                    model=settings.diarization_model,
                                    timeout=settings.diarization_timeout_seconds,
                                    api_keys=settings.gemini_api_keys, language=settings.asr_language,
                                    chunk_seconds=settings.gemini_asr_chunk_seconds,
                                    redis_url=settings.redis_url, rpm=settings.gemini_asr_rpm,
                                    tpm=settings.gemini_asr_tpm)
    if settings.diarization_provider == "energy":
        return EnergyDiarizationProvider(store)
    if settings.diarization_provider == "nemotron":
        return NemotronDiarizationProvider(
            store=store,
            base_url=settings.diarization_base_url,
            api_key=settings.diarization_api_key,
        )
    if settings.diarization_provider == "pyannote":
        from .pyannote import PyannoteDiarizationProvider

        return PyannoteDiarizationProvider(
            store=store,
            model=settings.diarization_model,
            device=settings.diarization_device,
            num_speakers=settings.diarization_num_speakers,
            min_speakers=settings.diarization_min_speakers,
            max_speakers=settings.diarization_max_speakers,
            model_dir=settings.diarization_model_dir,
            token=settings.hf_token,
        )
    if settings.diarization_provider == "pyannoteai":
        from .pyannoteai import PyannoteAiDiarizationProvider

        return PyannoteAiDiarizationProvider(
            store=store, base_url=settings.diarization_base_url, api_key=settings.diarization_api_key,
            model=settings.diarization_model, timeout=settings.diarization_timeout_seconds,
            poll_seconds=settings.diarization_poll_seconds, num_speakers=settings.diarization_num_speakers,
            min_speakers=settings.diarization_min_speakers, max_speakers=settings.diarization_max_speakers,
        )
    raise ValueError(f"Unsupported diarization provider: {settings.diarization_provider}")
