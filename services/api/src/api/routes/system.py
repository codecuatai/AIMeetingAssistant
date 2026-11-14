"""Khả năng provider để giao diện hiển thị đúng sau khi chuyển AI_MODE."""

from fastapi import APIRouter
from ai_runtime import diarization_capabilities

from core.config import settings
from modules.realtime.gemini_live import streaming_available

router = APIRouter()


@router.get("/ai-capabilities")
def ai_capabilities() -> dict[str, object]:
    """Chỉ công bố mode/khả năng, không trả key, token hoặc endpoint."""
    capabilities = diarization_capabilities(settings.diarization_provider)
    if settings.local_fallback is not None:
        local = diarization_capabilities(settings.local_fallback.diarization_provider)
        capabilities = {key: value and local[key] for key, value in capabilities.items()}
    result = {"aiMode": settings.ai_mode, "diarization": capabilities}
    result["realtime"] = {"available": streaming_available(settings), "protocolVersion": 2,
                          "supportsPartials": True, "frameMs": 100}
    if settings.ai_mode == "auto":
        result["speakerAutoMerge"] = bool(settings.auto_merge_speakers and settings.local_fallback is not None
                                         and settings.local_fallback.diarization_provider == "nemotron")
    return result
