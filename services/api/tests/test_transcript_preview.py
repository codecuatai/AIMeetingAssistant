import io
import json
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient

from core.config import Settings
from dependencies import meeting_repository
from main import app
from modules.realtime import asr


def test_realtime_hallucination_guard_drops_video_promo_phrases() -> None:
    assert asr.is_live_hallucination("Hãy subscribe cho kênh Ghiền Mì Gõ Để không bỏ lỡ những video hấp dẫn")
    assert asr.is_live_hallucination("Các bạn hãy đăng ký kênh để ủng hộ kênh của mình nhé")
    assert asr.is_live_hallucination("Cảm ơn các bạn đã theo dõi và hẹn gặp lại")
    assert not asr.is_live_hallucination("Khi mà tạo cái database mới, chúng ta mở SQL Server")


def test_realtime_hallucination_guard_sanitizes_segments() -> None:
    rows = asr._sanitize_live_segments([
        {"text": "Hãy subscribe cho kênh Ghiền Mì Gõ Để không bỏ lỡ những video hấp dẫn"},
        {"text": "Mở database và chọn New database"},
    ])
    assert [row["text"] for row in rows] == ["Mở database và chọn New database"]


def test_recording_segments_are_independent_and_preview_survives_reconnect(monkeypatch):
    calls = []

    async def recognize(payload, *, duration_seconds):
        calls.append(payload)
        return asr.RealtimeTranscript(
            payload.decode(),
            [{
                "sourceId": "live-1",
                "startTime": 0.25,
                "endTime": min(1.5, duration_seconds),
                "text": payload.decode(),
                "speakerLabel": "SPEAKER_01",
            }],
            duration_seconds,
        )

    monkeypatch.setattr(asr.realtime_asr, "transcribe", recognize)
    with TestClient(app) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "duy.lead@local.dev", "password": "Password123@"},
        )
        assert login.status_code == 200, login.text
        client.headers["Authorization"] = f"Bearer {login.json()['accessToken']}"
        mid = client.post("/api/v1/meetings", json={"title": "Preview", "anchorDatetime": "2026-10-29T10:00:00+07:00",
                                                  "operationalMode": "REALTIME_STREAMING"}).json()["meetingId"]
        client.post(f"/api/v1/meetings/{mid}/recording/start")
        for sequence, (offset, text) in enumerate([(0, "First"), (2.5, "Second")], start=1):
            with client.websocket_connect(f"/api/v1/meetings/{mid}/stream") as ws:
                assert ws.receive_json()["type"] == "connected"
                ws.send_json({"type": "audio.segment", "sequence": sequence, "offsetSeconds": offset, "durationSeconds": 2.5})
                ws.send_bytes(text.encode())
                while ws.receive_json().get("type") != "audio.ack":
                    pass
        preview = client.get(f"/api/v1/meetings/{mid}/transcript/preview").json()
        assert calls == [b"First", b"Second"]
        assert preview["text"] == "First Second" and preview["endSeconds"] == 5
        assert preview["isFinal"] is False and preview["source"] == "recording"
        assert preview["processingStatus"] == "IDLE"
        assert [(segment["startTime"], segment["endTime"]) for segment in preview["segments"]] == [
            (0.25, 1.5), (2.75, 4.0),
        ]
        assert {segment["speakerLabel"] for segment in preview["segments"]} == {"SPEAKER_UNKNOWN"}
        assert client.get(f"/api/v1/meetings/{mid}/transcript").json()["utterances"] == []
        # Changing revision must not leak provisional content from the previous recording.
        meeting_repository.get(mid).pipeline_revision += 1
        assert "text" not in client.get(f"/api/v1/meetings/{mid}/transcript/preview").json()
        client.delete(f"/api/v1/meetings/{mid}")


def test_missing_preview_meeting_is_404():
    with TestClient(app) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "duy.lead@local.dev", "password": "Password123@"},
        )
        assert login.status_code == 200, login.text
        client.headers["Authorization"] = f"Bearer {login.json()['accessToken']}"
        assert client.get("/api/v1/meetings/00000000-0000-0000-0000-000000000000/transcript/preview").status_code == 404


@pytest.mark.parametrize("quota", [False, True])
def test_gemini_recording_preview_uses_selected_mode_and_quota_fallback(monkeypatch, quota):
    monkeypatch.setenv("AI_MODE", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    monkeypatch.setenv("ASR_API_PROVIDER", "gemini")
    monkeypatch.setenv("DIARIZATION_API_PROVIDER", "gemini")
    monkeypatch.setenv("ASR_API_MODEL", "gemini-3.5-transcribe")
    config = Settings(_env_file=None)
    requests = []

    def response(req, timeout):
        body = json.loads(req.data)
        requests.append(body)
        assert body["input"][0]["mime_type"] == "audio/webm"
        if quota:
            raise HTTPError(req.full_url, 429, "quota", {}, None)
        return io.BytesIO(json.dumps({"status": "completed", "steps": [{"type": "model_output", "content": [{"text": "API text"}]}]}).encode())

    class Local:
        def __init__(self, settings):
            assert settings.ai_mode == "local"

        def transcribe(self, payload):
            return "Local text", []

    monkeypatch.setattr(asr.request, "urlopen", response)
    monkeypatch.setattr(asr, "LocalFasterWhisperRealtime", Local)
    result = asr.RealtimeAsr()._transcribe_sync(b"recording", 10, config)
    assert result.text == ("Local text" if quota else "API text")
    assert len(requests) == 1
