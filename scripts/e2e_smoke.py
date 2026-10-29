"""Live REST/WebSocket smoke test for the local Docker stack.

Run with the API virtualenv after ``docker compose up -d``.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import urllib.error
import urllib.request
from datetime import UTC, datetime
from uuid import uuid4


BASE_URL = os.getenv("E2E_BASE_URL", "http://localhost:8000").rstrip("/")
REQUEST_TIMEOUT = float(os.getenv("E2E_REQUEST_TIMEOUT", "20"))


def request(
    method: str,
    path: str,
    *,
    payload: object | None = None,
    token: str | None = None,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, object]:
    """Xử lý yêu cầu cho mô-đun này."""
    request_headers = {"Accept": "application/json", **(headers or {})}
    request_body = body
    if payload is not None:
        request_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request_headers.setdefault("Content-Type", "application/json")
    if token:
        request_headers["Authorization"] = f"Bearer {token}"
    request_obj = urllib.request.Request(
        f"{BASE_URL}{path}", data=request_body, headers=request_headers, method=method
    )
    try:
        with urllib.request.urlopen(request_obj, timeout=REQUEST_TIMEOUT) as response:
            raw = response.read()
            content_type = response.headers.get("Content-Type", "")
            if not raw:
                parsed = None
            elif "json" in content_type:
                parsed = json.loads(raw)
            else:
                parsed = raw.decode("utf-8")
            return response.status, parsed
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise AssertionError(f"{method} {path} returned {exc.code}: {detail}") from exc


def assert_status(status: int, expected: int, path: str) -> None:
    """Kiểm tra ràng buộc trạng thái và báo lỗi khi không hợp lệ."""
    if status != expected:
        raise AssertionError(f"{path}: expected {expected}, got {status}")


def run_rest_flow() -> dict[str, str]:
    """Chạy smoke test các endpoint REST theo vòng đời cuộc họp."""
    status, live = request("GET", "/api/health/live")
    assert_status(status, 200, "/api/health/live")
    assert isinstance(live, dict) and live["status"] == "ok"

    status, ready = request("GET", "/api/health/ready")
    assert_status(status, 200, "/api/health/ready")
    assert isinstance(ready, dict) and ready["status"] == "ok"

    email = f"e2e-{uuid4().hex}@example.com"
    password = "E2e-password-123!"
    status, registered = request(
        "POST",
        "/api/v1/auth/register",
        payload={
            "email": email,
            "password": password,
            "displayName": "E2E Tester",
            "organizationName": "E2E Organization",
        },
    )
    assert_status(status, 201, "/api/v1/auth/register")
    assert isinstance(registered, dict)

    status, logged_in = request(
        "POST", "/api/v1/auth/login", payload={"email": email, "password": password}
    )
    assert_status(status, 200, "/api/v1/auth/login")
    assert isinstance(logged_in, dict)
    token = str(logged_in["accessToken"])

    status, profile = request("GET", "/api/v1/auth/me", token=token)
    assert_status(status, 200, "/api/v1/auth/me")
    assert isinstance(profile, dict) and profile["email"] == email

    status, meetings = request("GET", "/api/v1/meetings?limit=10", token=token)
    assert_status(status, 200, "/api/v1/meetings")
    assert isinstance(meetings, dict)

    status, meeting = request(
        "POST",
        "/api/v1/meetings",
        token=token,
        payload={
            "title": "Live E2E meeting",
            "anchorDatetime": datetime.now(UTC).isoformat(),
            "operationalMode": "HYBRID_AUDIT",
        },
    )
    assert_status(status, 201, "POST /api/v1/meetings")
    assert isinstance(meeting, dict)
    meeting_id = str(meeting["meetingId"])

    status, fetched = request("GET", f"/api/v1/meetings/{meeting_id}", token=token)
    assert_status(status, 200, "GET /api/v1/meetings/{id}")
    assert isinstance(fetched, dict) and fetched["meetingId"] == meeting_id

    status, recording = request("POST", f"/api/v1/meetings/{meeting_id}/recording/start", token=token)
    assert_status(status, 200, "POST /recording/start")
    assert isinstance(recording, dict) and recording["status"] == "RECORDING"

    quote = "Lan sẽ cập nhật API trước thứ Sáu."
    process_payload = {
        "utterances": [
            {"sourceId": "s1", "startTime": 0, "endTime": 3, "speakerLabel": "Lan", "text": quote},
            {"sourceId": "s2", "startTime": 3, "endTime": 6, "speakerLabel": "Minh", "text": "Chốt giữ nguyên PostgreSQL schema."},
        ],
        "overview": "Kiểm tra live end-to-end.",
        "technicalTopics": ["API", "PostgreSQL"],
        "finalDecisions": [
            {
                "decisionId": "DEC-E2E",
                "status": "FINAL",
                "statement": "Giữ nguyên PostgreSQL schema.",
                "sourceIds": ["s2"],
                "exactQuote": "Chốt giữ nguyên PostgreSQL schema.",
            }
        ],
        "actionItems": [
            {
                "taskId": "ACT-E2E",
                "taskDescription": "Cập nhật API",
                "assignee": "Lan",
                "priority": "HIGH",
                "category": "DEV",
                "sourceIds": ["s1"],
                "exactQuote": quote,
            }
        ],
    }
    status, processed = request(
        "POST", f"/api/v1/meetings/{meeting_id}/recording/stop", token=token, payload=process_payload
    )
    assert_status(status, 200, "POST /recording/stop")
    assert isinstance(processed, dict) and processed["meeting"]["status"] == "VERIFIED_READY"

    status, transcript = request("GET", f"/api/v1/meetings/{meeting_id}/transcript", token=token)
    assert_status(status, 200, "GET /transcript")
    assert isinstance(transcript, dict) and len(transcript["utterances"]) == 2

    status, summary = request("GET", f"/api/v1/meetings/{meeting_id}/summary", token=token)
    assert_status(status, 200, "GET /summary")
    assert isinstance(summary, dict) and summary["meetingId"] == meeting_id

    status, chat = request(
        "POST", f"/api/v1/meetings/{meeting_id}/chat", token=token, payload={"question": "API"}
    )
    assert_status(status, 200, "POST /chat")
    assert isinstance(chat, dict) and chat["citations"]

    status, stream = request("GET", f"/api/v1/meetings/{meeting_id}/chat/stream?question=API", token=token)
    assert_status(status, 200, "GET /chat/stream")
    assert isinstance(stream, str) and "message.done" in stream and "citation" in stream

    status, action = request(
        "PATCH",
        f"/api/v1/meetings/{meeting_id}/actions/ACT-E2E",
        token=token,
        payload={"status": "IN_PROGRESS", "assignee": "Minh"},
    )
    assert_status(status, 200, "PATCH /actions/{task_id}")
    assert isinstance(action, dict) and action["assignee"] == "Minh"

    status, manual_action = request(
        "POST",
        f"/api/v1/meetings/{meeting_id}/actions",
        token=token,
        payload={"taskDescription": "Kiểm tra release", "assignee": "Mai", "priority": "MEDIUM", "category": "QA"},
    )
    assert_status(status, 200, "POST /actions")
    assert isinstance(manual_action, dict) and manual_action["assignee"] == "Mai"

    status, markdown_export = request(
        "POST", f"/api/v1/meetings/{meeting_id}/export", token=token, payload={"format": "markdown"}
    )
    assert_status(status, 200, "POST /export markdown")
    assert isinstance(markdown_export, dict)
    export_id = str(markdown_export["asset"]["assetId"])

    status, json_export = request(
        "POST", f"/api/v1/meetings/{meeting_id}/exports", token=token, payload={"format": "json"}
    )
    assert_status(status, 200, "POST /exports json")
    assert isinstance(json_export, dict)

    status, export_asset = request(
        "GET", f"/api/v1/meetings/{meeting_id}/exports/{export_id}", token=token
    )
    assert_status(status, 200, "GET /exports/{export_id}")
    assert isinstance(export_asset, dict) and export_asset["kind"] == "EXPORT"

    status, downloaded_export = request(
        "GET", f"/api/v1/meetings/{meeting_id}/exports/{export_id}/download", token=token
    )
    assert_status(status, 200, "GET /exports/{export_id}/download")
    assert isinstance(downloaded_export, str) and downloaded_export.startswith("# Live E2E meeting")

    wav = b"RIFF" + (28).to_bytes(4, "little") + b"WAVE" + b"\x00" * 20
    status, uploaded = request(
        "POST",
        f"/api/v1/meetings/{meeting_id}/assets",
        token=token,
        body=wav,
        headers={"X-Filename": "e2e.wav", "Content-Type": "audio/wav"},
    )
    assert_status(status, 201, "POST /assets")
    assert isinstance(uploaded, dict) and uploaded["kind"] == "ORIGINAL_MEDIA"

    status, assets = request("GET", f"/api/v1/meetings/{meeting_id}/assets", token=token)
    assert_status(status, 200, "GET /assets")
    assert isinstance(assets, list) and len(assets) >= 3

    status, upload_session = request(
        "POST",
        f"/api/v1/meetings/{meeting_id}/upload-session",
        token=token,
        payload={"filename": "session.wav", "contentType": "audio/wav", "byteSize": len(wav)},
    )
    assert_status(status, 200, "POST /upload-session")
    assert isinstance(upload_session, dict)
    status, completed = request(
        "POST",
        f"/api/v1/meetings/{meeting_id}/upload-complete",
        token=token,
        payload={"assetId": upload_session["assetId"], "sha256": hashlib.sha256(wav).hexdigest()},
    )
    assert_status(status, 200, "POST /upload-complete")
    assert isinstance(completed, dict) and completed["assetId"] == upload_session["assetId"]

    status, events = request("GET", f"/api/v1/meetings/{meeting_id}/events", token=token)
    assert_status(status, 200, "GET /events")
    assert isinstance(events, dict) and events["items"]

    status, reviewed = request(
        "POST", f"/api/v1/meetings/{meeting_id}/review", token=token, payload={"decision": "CONFIRM"}
    )
    assert_status(status, 200, "POST /review")
    assert isinstance(reviewed, dict) and reviewed["status"] == "EXPORTED"

    return {"meeting_id": meeting_id, "email": email, "token": token}


async def run_websocket_flow(meeting_id: str) -> None:
    """Kiểm tra bắt tay WebSocket và nhận sự kiện cuộc họp."""
    import websockets

    ws_url = BASE_URL.replace("http://", "ws://").replace("https://", "wss://")
    async with websockets.connect(f"{ws_url}/api/v1/meetings/{meeting_id}/stream") as socket:
        connected = json.loads(await socket.recv())
        assert connected["type"] == "connected"
        await socket.send(json.dumps({"type": "audio.chunk", "sequence": 0, "durationSeconds": 1.0}))
        acknowledgement = json.loads(await socket.recv())
        assert acknowledgement["type"] == "audio.ack"
        await socket.send(json.dumps({"type": "stream.stop"}))


if __name__ == "__main__":
    result = run_rest_flow()
    asyncio.run(run_websocket_flow(result["meeting_id"]))
    status, _ = request("DELETE", f"/api/v1/meetings/{result['meeting_id']}", token=result["token"])
    assert_status(status, 204, "DELETE /meetings/{id}")
    print(json.dumps({"status": "passed", "meeting_id": result["meeting_id"], "email": result["email"]}, ensure_ascii=False))
