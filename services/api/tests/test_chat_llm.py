"""Kiểm tra gọi LLM và xác minh nguồn dẫn trong hỏi đáp cuộc họp."""

import io
import json
from urllib.error import HTTPError, URLError

import pytest

from core.config import Settings
from modules.intelligence import chat


@pytest.fixture
def config():
    """Dùng cấu hình giả lập, không phụ thuộc API key trên máy phát triển."""
    return Settings(
        _env_file=None,
        llm_provider="openai_compatible",
        llm_base_url="http://llm.test/v1",
        llm_api_key="test-key",
        llm_model="meeting-model",
        llm_request_timeout_seconds=12,
    )


@pytest.fixture
def citations():
    """Nguồn dẫn có mốc thời gian do backend cung cấp."""
    return [{"sourceId": "s1", "text": "Lan sẽ cập nhật API.", "startTime": 1, "endTime": 3, "score": 1}]


def mock_result(monkeypatch, result):
    """Giả lập phản hồi giao thức chat completions của nhà cung cấp."""
    payload = json.dumps({"choices": [{"message": {"content": json.dumps(result)}}]}).encode()
    monkeypatch.setattr(chat.request, "urlopen", lambda req, timeout: io.BytesIO(payload))


@pytest.mark.parametrize("provider", ["openai_compatible", "gemini"])
def test_chat_calls_configured_model_and_keeps_verified_timestamps(monkeypatch, config, citations, provider):
    """Chỉ trả nguồn dẫn đã đối chiếu, giữ timestamp gốc từ transcript."""
    result = {"answer": "Lan phụ trách API.", "citations": [{"sourceId": "s1", "exactQuote": "Lan sẽ cập nhật API."}]}

    def respond(req, timeout):
        payload = json.loads(req.data)
        assert req.full_url == "http://llm.test/v1/chat/completions"
        assert req.get_header("Authorization") == "Bearer test-key"
        assert payload["model"] == "meeting-model"
        assert timeout == 12
        context = json.loads(payload["messages"][1]["content"])
        assert context["question"] == "Ai phụ trách API?"
        assert context["transcript"][0]["sourceId"] == "s1"
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps(result)}}]}).encode())

    monkeypatch.setattr(chat.request, "urlopen", respond)
    config = config.model_copy(update={"llm_provider": provider})
    answer, sources = chat.answer_from_evidence("Ai phụ trách API?", citations, config)
    assert answer == "Lan phụ trách API."
    assert sources == citations


@pytest.mark.parametrize("result", [
    {"answer": "Lan phụ trách.", "citations": [{"sourceId": "s99", "exactQuote": "Lan sẽ cập nhật API."}]},
    {"answer": "Lan phụ trách.", "citations": [{"sourceId": "s1", "exactQuote": "Minh sẽ cập nhật API."}]},
    {"answer": "Lan phụ trách.", "citations": [{"sourceId": "s1", "exactQuote": ""}]},
    {"answer": "Lan phụ trách."},
])
def test_chat_rejects_invalid_evidence(monkeypatch, config, citations, result):
    """Không công bố câu trả lời khi model bịa nguồn hoặc trích dẫn sai."""
    mock_result(monkeypatch, result)
    with pytest.raises(chat.ChatLlmError, match="nguồn dẫn hợp lệ"):
        chat.answer_from_evidence("Ai phụ trách?", citations, config)


def test_chat_abstains_when_model_has_no_evidence(monkeypatch, config, citations):
    """Không dùng câu trả lời không có bằng chứng của model."""
    mock_result(monkeypatch, {"answer": "Một nội dung không có nguồn.", "citations": []})
    assert chat.answer_from_evidence("Ai phụ trách?", citations, config) == (chat.NO_EVIDENCE, [])


def test_chat_does_not_call_model_without_retrieved_evidence(monkeypatch, config):
    """Không gửi câu hỏi thiếu ngữ cảnh tới model để tránh trả lời suy đoán."""
    def unexpected_request(*args, **kwargs):
        raise AssertionError("Không được gọi model khi không có bằng chứng")

    monkeypatch.setattr(chat.request, "urlopen", unexpected_request)
    assert chat.answer_from_evidence("Ai phụ trách?", [], config) == (chat.NO_EVIDENCE, [])


def test_chat_reports_provider_failure_without_exposing_details(monkeypatch, config, citations):
    """Lỗi dịch vụ được chuyển thành thông báo phù hợp, không lộ dữ liệu xác thực."""
    def unavailable(req, timeout):
        raise URLError("private-provider-detail")

    monkeypatch.setattr(chat.request, "urlopen", unavailable)
    with pytest.raises(chat.ChatLlmError, match="Không thể kết nối") as failure:
        chat.answer_from_evidence("Ai phụ trách?", citations, config)
    assert "private-provider-detail" not in str(failure.value)


@pytest.mark.parametrize("mode,status,should_fallback", [("auto", 429, True), ("auto", 402, True),
                                                        ("api_key", 429, False), ("auto", 401, False),
                                                        ("auto", 500, False)])
def test_chat_auto_fallback_calls_local_model_and_keeps_evidence_validation(monkeypatch, config, citations, mode, status, should_fallback):
    from ai_runtime import resolve_profile

    local = resolve_profile({"AI_MODE": "local", "LLM_LOCAL_PROVIDER": "ollama", "LLM_LOCAL_MODEL": "local-model"})
    config = config.model_copy(update={"ai_mode": mode, "local_fallback": local if mode == "auto" else None})
    calls = []

    def respond(req, timeout):
        calls.append(req.full_url)
        if len(calls) == 1:
            raise HTTPError(req.full_url, status, "private-provider-detail", {}, None)
        assert req.full_url == "http://localhost:11434/v1/chat/completions"
        assert json.loads(req.data)["model"] == "local-model"
        result = {"answer": "Lan phụ trách API.", "citations": [{"sourceId": "s1", "exactQuote": "Lan sẽ cập nhật API."}]}
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps(result)}}]}).encode())

    monkeypatch.setattr(chat.request, "urlopen", respond)
    if should_fallback:
        assert chat.answer_from_evidence("Ai phụ trách?", citations, config) == ("Lan phụ trách API.", citations)
        assert len(calls) == 2
    else:
        with pytest.raises(chat.ChatLlmError) as failure:
            chat.answer_from_evidence("Ai phụ trách?", citations, config)
        assert len(calls) == 1
        assert "private-provider-detail" not in str(failure.value)


def test_local_fallback_cannot_bypass_evidence_verification(monkeypatch, config, citations):
    from ai_runtime import resolve_profile

    local = resolve_profile({"AI_MODE": "local"})
    config = config.model_copy(update={"ai_mode": "auto", "local_fallback": local})
    calls = []

    def respond(req, timeout):
        calls.append(1)
        if len(calls) == 1:
            raise HTTPError(req.full_url, 429, "quota", {}, None)
        result = {"answer": "Unsupported", "citations": [{"sourceId": "s99", "exactQuote": "invented"}]}
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps(result)}}]}).encode())

    monkeypatch.setattr(chat.request, "urlopen", respond)
    with pytest.raises(chat.ChatLlmError, match="nguồn dẫn hợp lệ"):
        chat.answer_from_evidence("Ai phụ trách?", citations, config)
