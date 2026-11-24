"""Kiểm thử hành vi API và miền: backend routes."""

import io
import json
from urllib.parse import quote

from fastapi.testclient import TestClient

from api.routes import meetings as meeting_routes
from core.config import Settings
from main import app
from modules.intelligence import chat as chat_llm
from modules.realtime.asr import RealtimeTranscript, realtime_asr


def _authenticate(client: TestClient) -> None:
    if "Authorization" not in client.headers:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "duy.lead@local.dev", "password": "Password123@"},
        )
        assert login.status_code == 200, login.text
        client.headers["Authorization"] = f"Bearer {login.json()['accessToken']}"


def create_meeting(client: TestClient) -> str:
    """Tạo cuộc họp từ dữ liệu đầu vào."""
    _authenticate(client)
    response = client.post(
        "/api/v1/meetings",
        json={"title": "Backend test", "anchorDatetime": "2026-10-09T10:00:00+07:00"},
    )
    assert response.status_code == 201
    return response.json()["meetingId"]


def process_payload() -> dict[str, object]:
    """Xử lý process dữ liệu yêu cầu và cập nhật trạng thái cho bước tiếp theo."""
    return {
        "utterances": [
            {"sourceId": "s1", "startTime": 0, "endTime": 3, "speakerLabel": "Lan", "text": "Lan sẽ cập nhật API trước thứ Sáu."},
            {"sourceId": "s2", "startTime": 3, "endTime": 6, "speakerLabel": "Minh", "text": "Chốt giữ nguyên PostgreSQL schema."},
        ]
    }


def test_backend_exposes_transcript_chat_review_and_export(monkeypatch) -> None:
    """Kiểm tra backend exposes bản chép lời hỏi đáp duyệt nội dung and bản xuất theo hợp đồng của hệ thống."""
    # Cấu hình cũ không được phép chặn các tính năng AI đã được bật trở lại.
    monkeypatch.setenv("ENABLE_LLM_FEATURES", "false")
    monkeypatch.setattr(meeting_routes, "settings", Settings(
        _env_file=None,
        llm_provider="openai_compatible",
        llm_base_url="http://llm.test/v1",
        llm_api_key="test",
        llm_model="meeting-model",
    ))
    llm_requests = []

    def fake_llm(req, timeout):
        """Giả lập giao thức LLM, tránh gọi dịch vụ thật trong kiểm thử API."""
        llm_requests.append(json.loads(req.data))
        result = {"answer": "Lan phụ trách cập nhật API.", "citations": [
            {"sourceId": "s1", "exactQuote": "Lan sẽ cập nhật API trước thứ Sáu."},
        ]}
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps(result)}}]}).encode())

    monkeypatch.setattr(chat_llm.request, "urlopen", fake_llm)
    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        processed = client.post(f"/api/v1/meetings/{meeting_id}/process", json=process_payload())
        assert processed.status_code == 200, processed.text

        transcript = client.get(f"/api/v1/meetings/{meeting_id}/transcript")
        assert transcript.status_code == 200
        assert len(transcript.json()["utterances"]) == 2

        chat = client.post(f"/api/v1/meetings/{meeting_id}/chat", json={"question": "API"})
        assert chat.status_code == 200
        assert chat.json()["answer"] == "Lan phụ trách cập nhật API."
        assert chat.json()["citations"][0]["sourceIds"] == ["s1"]
        streamed = client.get(f"/api/v1/meetings/{meeting_id}/chat/stream", params={"question": "API"})
        assert streamed.status_code == 200
        assert "event: citation" in streamed.text
        assert "event: message.done" in streamed.text
        assert len(llm_requests) == 2
        assert all(payload["model"] == "meeting-model" for payload in llm_requests)
        assert client.get(f"/api/v1/meetings/{meeting_id}/summary").status_code == 200

        action_id = processed.json()["output"]["executiveSummary8Groups"]["actionItems"][0]["taskId"]
        updated = client.patch(
            f"/api/v1/meetings/{meeting_id}/actions/{action_id}",
            json={"status": "IN_PROGRESS", "assignee": "Minh"},
        )
        assert updated.status_code == 200
        assert updated.json()["status"] == "IN_PROGRESS"

        created = client.post(
            f"/api/v1/meetings/{meeting_id}/actions",
            json={
                "taskDescription": "Gửi checklist triển khai",
                "assignee": "Mai",
                "priority": "MEDIUM",
                "category": "Thủ công",
            },
        )
        assert created.status_code == 200, created.text
        assert created.json()["taskDescription"] == "Gửi checklist triển khai"

        exported = client.post(f"/api/v1/meetings/{meeting_id}/export", json={"format": "markdown"})
        assert exported.status_code == 200
        assert exported.json()["asset"]["kind"] == "EXPORT"

        reviewed = client.post(f"/api/v1/meetings/{meeting_id}/review", json={"decision": "CONFIRM"})
        assert reviewed.status_code == 200


def test_backend_validates_and_stores_audio_upload() -> None:
    """Kiểm tra backend validates and stores âm thanh tệp tải lên theo hợp đồng của hệ thống."""
    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        data = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 20
        response = client.post(
            f"/api/v1/meetings/{meeting_id}/assets",
            content=data,
            headers={"X-Filename": "meeting.wav", "Content-Type": "audio/wav"},
        )
        assert response.status_code == 201, response.text
        assert response.json()["kind"] == "ORIGINAL_MEDIA"


def test_backend_accepts_percent_encoded_utf8_filename() -> None:
    """Tên tệp tiếng Việt được mã hóa an toàn trong HTTP header."""
    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        filename = "Kỹ năng tổ chức 100% cuộc họp.mp4"
        response = client.post(
            f"/api/v1/meetings/{meeting_id}/assets",
            content=b"\x00" * 4 + b"ftyp" + b"\x00" * 20,
            headers={"X-Filename": f"UTF-8''{quote(filename)}", "Content-Type": "video/mp4"},
        )
        assert response.status_code == 201, response.text
        assert response.json()["kind"] == "ORIGINAL_MEDIA"


def test_backend_accepts_browser_recording_webm() -> None:
    """Kiểm tra backend accepts browser bản ghi âm webm theo hợp đồng của hệ thống."""
    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        response = client.post(
            f"/api/v1/meetings/{meeting_id}/assets",
            content=b"\x1a\x45\xdf\xa3" + b"\x00" * 20,
            headers={"X-Filename": "meeting-recording.webm", "Content-Type": "audio/webm"},
        )
        assert response.status_code == 201, response.text
        assert response.json()["kind"] == "ORIGINAL_MEDIA"


def test_backend_deletes_meeting_and_its_assets() -> None:
    """Kiểm tra backend deletes cuộc họp and its assets theo hợp đồng của hệ thống."""
    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        uploaded = client.post(
            f"/api/v1/meetings/{meeting_id}/assets",
            content=b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 20,
            headers={"X-Filename": "delete-me.wav", "Content-Type": "audio/wav"},
        )
        assert uploaded.status_code == 201

        deleted = client.delete(f"/api/v1/meetings/{meeting_id}")
        assert deleted.status_code == 204
        assert client.get(f"/api/v1/meetings/{meeting_id}").status_code == 404
        assert client.get(f"/api/v1/meetings/{meeting_id}/assets").status_code == 404


def test_backend_returns_not_found_for_missing_meeting_subresources() -> None:
    """Kiểm tra backend returns not found for missing cuộc họp subresources theo hợp đồng của hệ thống."""
    with TestClient(app) as client:
        _authenticate(client)
        assert client.post("/api/v1/meetings/missing/chat", json={"question": "API"}).status_code == 404
        assert client.post(
            "/api/v1/meetings/missing/upload-complete",
            json={"assetId": "missing", "sha256": "a" * 64},
        ).status_code == 404
        assert client.get("/api/v1/meetings/missing/exports/missing").status_code == 404


def test_realtime_stream_emits_partial_and_final_transcript(monkeypatch) -> None:
    """Kiểm tra realtime stream emits partial and final bản chép lời theo hợp đồng của hệ thống."""
    async def fake_transcribe(payload: bytes, *, duration_seconds: float) -> RealtimeTranscript:
        """Trả transcript giả lập để kiểm thử luồng realtime."""
        assert payload
        return RealtimeTranscript(
            text="Xin chào cuộc họp",
            segments=[
                {
                    "sourceId": "live-1",
                    "startTime": 0.0,
                    "endTime": duration_seconds,
                    "text": "Xin chào cuộc họp",
                    "speakerLabel": "SPEAKER_01",
                }
            ],
            duration_seconds=duration_seconds,
        )

    monkeypatch.setattr(realtime_asr, "transcribe", fake_transcribe)
    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        with client.websocket_connect(f"/api/v1/meetings/{meeting_id}/stream") as socket:
            assert socket.receive_json()["type"] == "connected"
            socket.send_json({"type": "audio.chunk", "sequence": 0, "durationSeconds": 2.5})
            socket.send_bytes(b"webm-header-and-first-chunk")
            socket.send_json({"type": "audio.chunk", "sequence": 1, "durationSeconds": 5.0})
            socket.send_bytes(b"second-chunk")

            events: list[dict[str, object]] = []
            while not any(event.get("eventType") == "transcript.partial" for event in events):
                events.append(socket.receive_json())
            partial = next(event for event in events if event.get("eventType") == "transcript.partial")
            assert partial["payload"]["text"] == "Xin chào cuộc họp"
            assert partial["payload"]["segments"][0]["speakerLabel"] == "SPEAKER_01"

            socket.send_json({"type": "stream.stop"})
            final_events: list[dict[str, object]] = []
            while not any(event.get("eventType") == "transcript.finalized" for event in final_events):
                final_events.append(socket.receive_json())
            final = next(event for event in final_events if event.get("eventType") == "transcript.finalized")
            assert final["payload"]["isFinal"] is True
