"""Khả năng provider để giao diện hiển thị đúng sau khi chuyển AI_MODE."""

from fastapi import APIRouter
from ai_runtime import diarization_capabilities

from core.config import settings

router = APIRouter()


@router.get("/ai-capabilities")
def ai_capabilities() -> dict[str, object]:
    """Chỉ công bố mode/khả năng, không trả key, token hoặc endpoint."""
    return {"aiMode": settings.ai_mode, "diarization": diarization_capabilities(settings.diarization_provider)}
