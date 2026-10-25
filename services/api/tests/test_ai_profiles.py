"""Chế độ runtime của API và khả năng trả về cho web."""
import io
import json

from fastapi.testclient import TestClient

from api.routes import system
from core.config import Settings
from main import app
from modules.realtime import asr


def set_api_environment(monkeypatch):
    values = {
        "AI_MODE": "api_key", "ASR_API_PROVIDER": "openai_compatible", "ASR_API_MODEL": "speech-api",
        "ASR_API_BASE_URL": "https://speech.test/v1", "ASR_API_KEY": "asr-key",
        "DIARIZATION_API_PROVIDER": "pyannoteai", "DIARIZATION_API_BASE_URL": "https://api.pyannote.ai/v1",
        "DIARIZATION_API_KEY": "diar-key", "LLM_API_PROVIDER": "gemini",
        "LLM_API_MODEL": "gemini-3.5-flash-lite", "LLM_API_KEY": "llm-key",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    return Settings(_env_file=None)


def test_api_mode_routes_realtime_to_remote_and_ignores_old_groq_key(monkeypatch):
    config = set_api_environment(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "wrong-key")
    monkeypatch.setattr(asr, "settings", config)

    def unexpected_local(*args, **kwargs):
        raise AssertionError("API mode không được khởi tạo ASR local")

    def remote(req, timeout):
        assert req.full_url == "https://speech.test/v1/audio/transcriptions"
        assert req.get_header("Authorization") == "Bearer asr-key"
        return io.BytesIO(json.dumps({"segments": [{"start": 0, "end": 2, "text": "Xin chào"}]}).encode())

    monkeypatch.setattr(asr, "LocalFasterWhisperRealtime", unexpected_local)
    monkeypatch.setattr(asr.request, "urlopen", remote)
    result = asr.RealtimeAsr()._transcribe_sync(b"webm", 2)
    assert result.text == "Xin chào"
    assert config.llm_model == "gemini-3.5-flash-lite"


def test_capabilities_change_at_runtime_without_frontend_build_or_secrets(monkeypatch):
    config = set_api_environment(monkeypatch)
    monkeypatch.setattr(system, "settings", config)
    with TestClient(app) as client:
        response = client.get("/api/v1/system/ai-capabilities")
        assert response.json() == {"aiMode": "api_key", "diarization": {"canRetry": True, "supportsSpeakerBounds": True}}
        assert "key" not in response.text.replace("api_key", "")
        monkeypatch.setattr(system, "settings", config.model_copy(update={"ai_mode": "local", "diarization_provider": "nemotron"}))
        assert client.get("/api/v1/system/ai-capabilities").json()["diarization"] == {"canRetry": True, "supportsSpeakerBounds": False}
