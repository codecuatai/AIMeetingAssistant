"""Auto dùng API trước, fallback có giới hạn và giữ đúng nguồn xử lý."""

from dataclasses import replace
from types import SimpleNamespace
from urllib.error import HTTPError, URLError

import pytest

from ai_runtime import ApiQuotaError, resolve_profile
from core.config import WorkerSettings
from infrastructure.storage import MemoryObjectStore
from providers.asr.factory import build_asr_provider
from providers.asr.gemini import GeminiSpeechProvider
from providers.auto import AutoProvider
from providers.llm.config import LlmSettings
from providers.llm.factory import build_llm_provider


def profiles():
    return resolve_profile({
        "AI_MODE": "auto", "GEMINI_API_KEY": "cloud-secret",
        "ASR_API_PROVIDER": "gemini", "DIARIZATION_API_PROVIDER": "gemini",
        "LLM_LOCAL_PROVIDER": "heuristic",
    })


@pytest.mark.parametrize("failure", [None, ApiQuotaError("quota"), HTTPError("https://api.test", 429, "quota", {}, None)])
def test_llm_prefers_api_and_only_builds_local_after_quota(failure):
    config = profiles()
    calls = []

    def remote(*args, **kwargs):
        calls.append("api")
        if failure is not None:
            raise failure
        return {"answer": "api"}

    def local():
        calls.append("initialize-local")
        return SimpleNamespace(generate=lambda *a, **kw: {"answer": "local"})

    provider = AutoProvider(SimpleNamespace(generate=remote), {"generate": local}, config, config.local_fallback)
    assert provider.generate("prompt", schema_name="test", context=["s1"]) == {"answer": "local" if failure else "api"}
    assert calls == (["api", "initialize-local"] if failure else ["api"])
    assert provider.metadata("llm")["executionMode"] == ("local" if failure else "api_key")


@pytest.mark.parametrize("failure", [HTTPError("https://api.test", 401, "auth", {}, None),
                                     HTTPError("https://api.test", 500, "server", {}, None),
                                     URLError("offline"), ValueError("bad JSON")])
def test_other_failures_do_not_initialize_local(failure):
    config = profiles()

    def remote(*args, **kwargs):
        raise failure

    def forbidden():
        pytest.fail("Local must not be initialized")

    provider = AutoProvider(SimpleNamespace(generate=remote), {"generate": forbidden}, config, config.local_fallback)
    with pytest.raises(type(failure)):
        provider.generate("prompt", schema_name="test", context=[])


def test_gemini_speech_fallback_survives_worker_recreation_and_keeps_audio_separate(monkeypatch):
    config = profiles()
    settings = WorkerSettings(**config.as_settings())
    store = MemoryObjectStore()
    calls = []

    def remote(*args, **kwargs):
        calls.append("api")
        raise ApiQuotaError("quota")

    monkeypatch.setattr(GeminiSpeechProvider, "transcribe", remote)
    monkeypatch.setattr(GeminiSpeechProvider, "diarize", remote)
    from providers.asr.faster_whisper import FasterWhisperAsrProvider
    from providers.diarization.energy import EnergyDiarizationProvider
    monkeypatch.setattr(FasterWhisperAsrProvider, "transcribe", lambda *a, **kw: ["local-transcript"])
    monkeypatch.setattr(EnergyDiarizationProvider, "diarize", lambda *a, **kw: ["local-speaker"])

    provider = build_asr_provider(settings, store)
    assert provider.transcribe("audio-1.wav") == ["local-transcript"]
    # Giả lập task/stage ở process khác hoặc sau khi worker khởi động lại.
    recreated = build_asr_provider(settings, store)
    assert recreated.diarize("audio-1.wav") == ["local-speaker"]
    assert calls == ["api"]
    assert recreated.metadata("diarization")["provider"] == "energy"
    provider.transcribe("audio-2.wav")
    assert calls == ["api", "api"]


def test_local_error_is_propagated_without_retrying_api():
    config = profiles()
    calls = []

    def remote(*args, **kwargs):
        calls.append("api")
        raise ApiQuotaError("quota")

    def local(*args, **kwargs):
        calls.append("local")
        raise RuntimeError("Ollama unavailable")

    provider = AutoProvider(SimpleNamespace(generate=remote), {
        "generate": lambda: SimpleNamespace(generate=local),
    }, config, config.local_fallback)
    with pytest.raises(RuntimeError, match="Ollama unavailable"):
        provider.generate("prompt", schema_name="test", context=[])
    assert calls == ["api", "local"]


def test_llm_factory_wires_auto_and_preserves_api_only_mode():
    config = profiles()
    assert isinstance(build_llm_provider(LlmSettings.from_runtime(config)), AutoProvider)
    assert not isinstance(build_llm_provider(LlmSettings.from_runtime(replace(config, ai_mode="api_key", local_fallback=None))), AutoProvider)


def test_gemini_http_429_is_sanitized_but_still_triggers_auto(monkeypatch):
    from urllib import request

    def quota(*args, **kwargs):
        raise HTTPError("https://api.test?secret=private", 429, "private", {}, None)

    monkeypatch.setattr(request, "urlopen", quota)
    with pytest.raises(ApiQuotaError) as failure:
        GeminiSpeechProvider._open(request.Request("https://api.test"))
    assert "private" not in str(failure.value)
