"""Kiểm thử hành vi API và miền: cuộc họp API."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from celery import Celery
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from dependencies import meeting_repository
from main import app
from modules.meetings.lifecycle import MeetingStatus


FIXTURE = Path(__file__).parent / "fixtures" / "sprint14_process.json"
CONTRACT_SCHEMA = Path(__file__).parents[3] / "packages" / "contracts" / "json" / "meeting-output.schema.json"


def create_meeting(client: TestClient) -> str:
    """Tạo cuộc họp từ dữ liệu đầu vào."""
    if "Authorization" not in client.headers:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "duy.lead@local.dev", "password": "Password123@"},
        )
        assert login.status_code == 200, login.text
        client.headers["Authorization"] = f"Bearer {login.json()['accessToken']}"
    response = client.post(
        "/api/v1/meetings",
        json={
            "title": "Sprint 14 Review",
            "anchorDatetime": "2026-10-06T14:00:00+07:00",
            "operationalMode": "HYBRID_AUDIT",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["meetingId"]


def test_meeting_vertical_slice_produces_evidence_grounded_output() -> None:
    """Kiểm tra cuộc họp vertical slice produces bằng chứng grounded đầu ra theo hợp đồng của hệ thống."""
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))

    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        response = client.post(f"/api/v1/meetings/{meeting_id}/process", json=payload)

        assert response.status_code == 200, response.text
        body = response.json()
        assert body["meeting"]["status"] == "VERIFIED_READY"
        assert body["rejectedItems"] == []

        groups = body["output"]["executiveSummary8Groups"]
        schema = json.loads(CONTRACT_SCHEMA.read_text(encoding="utf-8"))
        errors = list(Draft202012Validator(schema).iter_errors(body["output"]))
        assert errors == [], "meeting output violates JSON Schema: " + "; ".join(error.message for error in errors)
        assert groups["finalDecisions"][0]["decisionId"] == "DEC-01"
        assert groups["actionItems"][0]["startTime"] == 16.0
        assert groups["actionItems"][0]["endTime"] == 58.0
        assert groups["actionItems"][1]["isUnassigned"] is True
        assert groups["actionItems"][1]["alertBadge"] == "[⚠️ CHƯA GIAO]"
        assert groups["actionItems"][1]["status"] == "UNASSIGNED_ALERT"

        summary = client.get(f"/api/v1/meetings/{meeting_id}/summary")
        assert summary.status_code == 200
        assert summary.json()["meetingId"] == meeting_id


def test_meeting_vertical_slice_rejects_unverifiable_candidate() -> None:
    """Kiểm tra cuộc họp vertical slice rejects unverifiable đề xuất theo hợp đồng của hệ thống."""
    payload = {
        "utterances": [
            {
                "sourceId": "s1",
                "startTime": 0,
                "endTime": 10,
                "speakerLabel": "Lan",
                "text": "Chúng ta sẽ cập nhật tài liệu API.",
            }
        ],
        "overview": "Một nội dung cần được kiểm chứng.",
        "actionItems": [
            {
                "taskId": "ACT-INVALID",
                "taskDescription": "Nội dung không có trong transcript",
                "assignee": "Lan",
                "priority": "MEDIUM",
                "category": "DOCS",
                "sourceIds": ["s1"],
                "exactQuote": "Nội dung này không xuất hiện trong transcript.",
            }
        ],
    }

    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        response = client.post(f"/api/v1/meetings/{meeting_id}/process", json=payload)

        assert response.status_code == 200, response.text
        assert response.json()["output"]["executiveSummary8Groups"]["actionItems"] == []
        assert response.json()["rejectedItems"][0]["itemId"] == "ACT-INVALID"
        assert "below threshold" in response.json()["rejectedItems"][0]["reason"]


def test_processing_a_ready_meeting_returns_state_conflict() -> None:
    """Kiểm tra processing a sẵn sàng cuộc họp returns trạng thái conflict theo hợp đồng của hệ thống."""
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))

    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        first = client.post(f"/api/v1/meetings/{meeting_id}/process", json=payload)
        assert first.status_code == 200

        second = client.post(f"/api/v1/meetings/{meeting_id}/process", json=payload)
        assert second.status_code == 409


def test_export_download_returns_markdown_attachment() -> None:
    """Kiểm tra bản xuất download returns markdown attachment theo hợp đồng của hệ thống."""
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))

    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        processed = client.post(f"/api/v1/meetings/{meeting_id}/process", json=payload)
        assert processed.status_code == 200

        exported = client.post(f"/api/v1/meetings/{meeting_id}/export", json={"format": "markdown"})
        assert exported.status_code == 200, exported.text
        export_id = exported.json()["asset"]["assetId"]

        downloaded = client.get(f"/api/v1/meetings/{meeting_id}/exports/{export_id}/download")
        assert downloaded.status_code == 200, downloaded.text
        assert downloaded.headers["content-disposition"].startswith("attachment;")
        assert downloaded.text.startswith("# Sprint 14 Review")


@pytest.mark.parametrize("queue_ok", [True, False])
@pytest.mark.parametrize("previous_status", [MeetingStatus.VERIFIED_READY, MeetingStatus.FAILED])
def test_full_reprocessing_uses_new_revision_and_rolls_back_on_queue_failure(monkeypatch, queue_ok, previous_status):
    """Đổi mode rồi chạy lại toàn bộ không lấy nhầm checkpoint revision cũ."""
    queued = []

    def queue(_self, name, args, queue):
        queued.append(args)
        if not queue_ok:
            raise ConnectionError("unavailable")
        return SimpleNamespace(id="new-run")

    monkeypatch.setattr(Celery, "send_task", queue)
    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        record = meeting_repository.get(meeting_id)
        record.status = previous_status
        old_revision = record.pipeline_revision
        meeting_repository.save(record)
        response = client.post(f"/api/v1/meetings/{meeting_id}/pipeline")
        assert response.status_code == (202 if queue_ok else 503)
        assert queued == [[meeting_id, old_revision + 1]]
        current = client.get(f"/api/v1/meetings/{meeting_id}").json()
        assert current["pipelineRevision"] == old_revision + (1 if queue_ok else 0)
        assert current["status"] == ("UPLOADING" if queue_ok else previous_status)


@pytest.mark.parametrize("previous_status", [MeetingStatus.FAILED, MeetingStatus.TRANSCRIPT_READY])
def test_summary_generation_queues_pipeline_once(monkeypatch, previous_status) -> None:
    """Tạo biên bản từ bản ghi cũ hoặc chạy lại bước AI lỗi, không gửi tác vụ trùng."""
    queued: list[tuple[str, list[object], str]] = []

    def fake_send_task(_self, name, args, queue):
        """Ghi nhận tác vụ giả lập thay cho Celery thật trong kiểm thử."""
        queued.append((name, args, queue))
        return SimpleNamespace(id="retry-task")

    monkeypatch.setattr(Celery, "send_task", fake_send_task)
    stages = [{"stage": "SPEAKER_DIARIZATION", "status": "COMPLETED"}]
    if previous_status == MeetingStatus.FAILED:
        stages.append({"stage": "INTELLIGENCE", "status": "FAILED"})
    monkeypatch.setattr(meeting_repository, "stage_runs", lambda _id, _rev: stages)

    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        record = meeting_repository.get(meeting_id)
        record.status = previous_status
        meeting_repository.save(record)

        response = client.post(f"/api/v1/meetings/{meeting_id}/summary/retry")
        assert response.status_code == 202, response.text
        assert response.json()["taskId"] == "retry-task"
        assert queued == [("tasks.dispatch_pipeline", [meeting_id, record.pipeline_revision], "meeting-processing")]
        assert client.get(f"/api/v1/meetings/{meeting_id}").json()["status"] == "EXTRACTING_LLM"
        assert client.post(f"/api/v1/meetings/{meeting_id}/summary/retry").status_code == 409


@pytest.mark.parametrize("previous_status", [MeetingStatus.FAILED, MeetingStatus.TRANSCRIPT_READY])
def test_summary_generation_restores_status_if_queue_is_unavailable(monkeypatch, previous_status) -> None:
    """Giữ trạng thái trước đó nếu không gửi được yêu cầu tạo biên bản."""
    def unavailable_queue(_self, name, args, queue):
        """Giả lập queue không khả dụng để kiểm tra hành vi retry."""
        raise ConnectionError("queue unavailable")

    monkeypatch.setattr(Celery, "send_task", unavailable_queue)
    stages = [{"stage": "SPEAKER_DIARIZATION", "status": "COMPLETED"}]
    if previous_status == MeetingStatus.FAILED:
        stages.append({"stage": "INTELLIGENCE", "status": "FAILED"})
    monkeypatch.setattr(meeting_repository, "stage_runs", lambda _id, _rev: stages)

    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        record = meeting_repository.get(meeting_id)
        record.status = previous_status
        meeting_repository.save(record)

        response = client.post(f"/api/v1/meetings/{meeting_id}/summary/retry")
        assert response.status_code == 503
        assert client.get(f"/api/v1/meetings/{meeting_id}").json()["status"] == previous_status
