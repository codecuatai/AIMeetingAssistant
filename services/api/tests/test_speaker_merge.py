"""Gộp nhãn bằng xác nhận của người dùng, không thay đổi nguồn dẫn."""

import pytest
from fastapi.testclient import TestClient

from dependencies import meeting_repository
from main import app
from modules.meetings.lifecycle import MeetingStatus


def ready_meeting(client):
    if "Authorization" not in client.headers:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "duy.lead@local.dev", "password": "Password123@"},
        )
        assert login.status_code == 200, login.text
        client.headers["Authorization"] = f"Bearer {login.json()['accessToken']}"
    meeting = client.post("/api/v1/meetings", json={
        "title": "Speaker correction test", "anchorDatetime": "2026-10-29T08:00:00Z", "operationalMode": "HYBRID_AUDIT",
    }).json()["meetingId"]
    result = client.post(f"/api/v1/meetings/{meeting}/process", json={"utterances": [
        {"sourceId": f"s{i+1}", "startTime": i * 2, "endTime": i * 2 + 1, "text": f"Đoạn hội thoại {i}", "speakerLabel": f"SPEAKER_{i:02d}"}
        for i in range(3)
    ]})
    assert result.status_code == 200, result.text
    return meeting


def test_merge_preserves_text_timestamps_ids_and_summary_and_flattens_aliases():
    with TestClient(app) as client:
        mid = ready_meeting(client)
        before = client.get(f"/api/v1/meetings/{mid}/transcript").json()["utterances"]
        summary = client.get(f"/api/v1/meetings/{mid}/summary").json()
        merged = client.post(f"/api/v1/meetings/{mid}/speakers/merge", json={"sourceSpeaker": "SPEAKER_01", "targetSpeaker": "SPEAKER_02"})
        assert merged.status_code == 200, merged.text
        assert merged.json()["updatedUtterances"] == 1
        after = client.get(f"/api/v1/meetings/{mid}/transcript").json()["utterances"]
        assert after == [{**row, "speakerLabel": "SPEAKER_02" if row["speakerLabel"] == "SPEAKER_01" else row["speakerLabel"]} for row in before]
        assert client.get(f"/api/v1/meetings/{mid}/summary").json() == summary
        merged = client.post(f"/api/v1/meetings/{mid}/speakers/merge", json={"sourceSpeaker": "SPEAKER_02", "targetSpeaker": "SPEAKER_00"})
        assert merged.status_code == 200
        assert meeting_repository.get(mid).speaker_corrections == {"SPEAKER_01": "SPEAKER_00", "SPEAKER_02": "SPEAKER_00"}


@pytest.mark.parametrize("source,target", [("SPEAKER_00", "SPEAKER_00"), ("SPEAKER_99", "SPEAKER_02"), ("SPEAKER_00", "SPEAKER_UNKNOWN")])
def test_invalid_merges_do_not_mutate_transcript(source, target):
    with TestClient(app) as client:
        mid = ready_meeting(client)
        before = client.get(f"/api/v1/meetings/{mid}/transcript").json()
        response = client.post(f"/api/v1/meetings/{mid}/speakers/merge", json={"sourceSpeaker": source, "targetSpeaker": target})
        assert response.status_code == 422
        assert client.get(f"/api/v1/meetings/{mid}/transcript").json() == before


def test_merge_is_blocked_while_pipeline_is_changing_transcript():
    with TestClient(app) as client:
        mid = ready_meeting(client)
        meeting_repository.get(mid).status = MeetingStatus.ALIGNING_SPEAKERS
        response = client.post(f"/api/v1/meetings/{mid}/speakers/merge", json={"sourceSpeaker": "SPEAKER_01", "targetSpeaker": "SPEAKER_02"})
        assert response.status_code == 409


def test_single_utterance_speaker_correction_preserves_other_utterances():
    with TestClient(app) as client:
        mid = ready_meeting(client)
        before = client.get(f"/api/v1/meetings/{mid}/transcript").json()["utterances"]
        response = client.patch(f"/api/v1/meetings/{mid}/transcript/speaker", json={
            "sourceId": "s1", "speakerLabel": "SPEAKER_02",
        })
        assert response.status_code == 200, response.text
        after = client.get(f"/api/v1/meetings/{mid}/transcript").json()["utterances"]
        assert after[0]["speakerLabel"] == "SPEAKER_02"
        assert after[1] == before[1]
        assert after[2] == before[2]


def test_single_utterance_rejects_unknown_source_or_speaker():
    with TestClient(app) as client:
        mid = ready_meeting(client)
        for source, speaker in [("missing", "SPEAKER_02"), ("s1", "SPEAKER_99")]:
            response = client.patch(f"/api/v1/meetings/{mid}/transcript/speaker", json={
                "sourceId": source, "speakerLabel": speaker,
            })
            assert response.status_code == 422
