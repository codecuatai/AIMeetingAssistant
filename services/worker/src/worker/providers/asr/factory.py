from __future__ import annotations

from worker.core.config import WorkerSettings
from worker.infrastructure.storage import ObjectStore

from .openai_compatible import OpenAICompatibleAsrProvider
from .sidecar import SidecarAsrProvider


def build_asr_provider(settings: WorkerSettings, store: ObjectStore):
    if settings.asr_provider in {"groq", "openai_compatible"}:
        base_url = settings.asr_base_url
        api_key = settings.asr_api_key
        model = settings.asr_model
        if settings.asr_provider == "groq":
            base_url = base_url or "https://api.groq.com/openai/v1"
            api_key = settings.groq_api_key or api_key
            model = model or "whisper-large-v3-turbo"
        return OpenAICompatibleAsrProvider(
            base_url=base_url,
            api_key=api_key,
            model=model,
            language=settings.asr_language,
            max_file_bytes=settings.asr_max_file_bytes,
            store=store,
        )
    return SidecarAsrProvider(store)
