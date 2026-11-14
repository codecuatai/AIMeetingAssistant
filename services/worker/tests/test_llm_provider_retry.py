"""Transient model outages should not fail an otherwise complete meeting."""

import io
import json
from urllib.error import HTTPError

import pytest

from providers.llm.openai_compatible import OpenAICompatibleStructuredLlm, reset_fallback_state


@pytest.fixture(autouse=True)
def clean_fallback_state():
    reset_fallback_state()
    yield
    reset_fallback_state()


def _provider(*, api_keys: tuple[str, ...] = (), fallback_model: str | None = None) -> OpenAICompatibleStructuredLlm:
    return OpenAICompatibleStructuredLlm(base_url="https://example.test/v1", api_key="test-key", model="model", api_keys=api_keys, fallback_model=fallback_model)


def test_retries_temporary_503_then_returns_json(monkeypatch) -> None:
    from providers.llm import openai_compatible

    attempts = []
    delays = []

    def fake_urlopen(req, timeout):
        attempts.append(req)
        if len(attempts) < 3:
            raise HTTPError(req.full_url, 503, "unavailable", {}, io.BytesIO())
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": '{"ok": true}'}}]}).encode())

    monkeypatch.setattr(openai_compatible.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(openai_compatible.time, "sleep", delays.append)
    assert _provider().generate("prompt", schema_name="test", context=["s1"]) == {"ok": True}
    assert len(attempts) == 3
    assert delays == [1.0, 2.0]


def test_does_not_retry_bad_request(monkeypatch) -> None:
    from providers.llm import openai_compatible

    attempts = []

    def fake_urlopen(req, timeout):
        attempts.append(req)
        raise HTTPError(req.full_url, 400, "bad request", {}, io.BytesIO())

    monkeypatch.setattr(openai_compatible.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(openai_compatible.time, "sleep", lambda _: pytest.fail("unexpected sleep"))
    with pytest.raises(HTTPError) as exc:
        _provider().generate("prompt", schema_name="test", context=["s1"])
    assert exc.value.code == 400
    assert len(attempts) == 1


def test_rotates_keys_after_temporary_server_failure(monkeypatch) -> None:
    from providers.llm import openai_compatible

    seen_keys = []

    def fake_urlopen(req, timeout):
        seen_keys.append(req.get_header("Authorization"))
        if len(seen_keys) == 1:
            raise HTTPError(req.full_url, 503, "unavailable", {}, io.BytesIO())
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": '{"ok": true}'}}]}).encode())

    monkeypatch.setattr(openai_compatible.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(openai_compatible.time, "sleep", lambda _: None)
    assert _provider(api_keys=("first", "second")).generate("prompt", schema_name="test", context=[]) == {"ok": True}
    assert seen_keys == ["Bearer first", "Bearer second"]


def test_uses_fallback_model_on_first_server_failure(monkeypatch) -> None:
    from providers.llm import openai_compatible

    seen_models = []

    def fake_urlopen(req, timeout):
        seen_models.append(json.loads(req.data)["model"])
        if len(seen_models) < 2:
            raise HTTPError(req.full_url, 503, "unavailable", {}, io.BytesIO())
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": '{"ok": true}'}}]}).encode())

    monkeypatch.setattr(openai_compatible.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(openai_compatible.time, "sleep", lambda _: None)
    provider = _provider(fallback_model="backup")
    assert provider.generate("prompt", schema_name="test", context=[]) == {"ok": True}
    assert seen_models == ["model", "backup"]
    assert provider.models_used == {"backup"}
    assert provider.last_model == "backup"


def test_fallback_model_persists_across_new_instances_within_cooldown(monkeypatch) -> None:
    from providers.llm import openai_compatible

    seen_models = []

    def fake_urlopen(req, timeout):
        seen_models.append(json.loads(req.data)["model"])
        if len(seen_models) == 1:
            raise HTTPError(req.full_url, 503, "unavailable", {}, io.BytesIO())
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": '{"ok": true}'}}]}).encode())

    monkeypatch.setattr(openai_compatible.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(openai_compatible.time, "sleep", lambda _: None)

    # First instance fails on primary model once, then switches to backup
    first_provider = _provider(fallback_model="backup")
    assert first_provider.generate("prompt 1", schema_name="test", context=[]) == {"ok": True}
    assert seen_models == ["model", "backup"]

    # Second instance (like a new Celery task) should immediately use backup model without failing attempt 0
    second_provider = _provider(fallback_model="backup")
    assert second_provider.generate("prompt 2", schema_name="test", context=[]) == {"ok": True}
    assert seen_models == ["model", "backup", "backup"]
    assert second_provider.last_model == "backup"
