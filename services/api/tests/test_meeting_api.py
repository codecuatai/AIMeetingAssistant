import json
from pathlib import Path

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from main import app


FIXTURE = Path(__file__).parent / "fixtures" / "sprint14_process.json"
CONTRACT_SCHEMA = Path(__file__).parents[3] / "packages" / "contracts" / "json" / "meeting-output.schema.json"


def create_meeting(client: TestClient) -> str:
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
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))

    with TestClient(app) as client:
        meeting_id = create_meeting(client)
        first = client.post(f"/api/v1/meetings/{meeting_id}/process", json=payload)
        assert first.status_code == 200

        second = client.post(f"/api/v1/meetings/{meeting_id}/process", json=payload)
        assert second.status_code == 409


def test_export_download_returns_markdown_attachment() -> None:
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
