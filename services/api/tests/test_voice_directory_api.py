"""Kiểm thử Danh bạ giọng nói nội bộ (không cần tài khoản) và gán/lưu giọng trực tiếp từ cuộc họp."""

from __future__ import annotations

import io
import math
import struct
import wave

import pytest
from fastapi.testclient import TestClient

from core.security import hash_password
from dependencies import identity_repository, identity_service, object_storage
from main import app
from modules.voice import enrollment as voice_enrollment_module


def _build_sine_wav(duration_seconds: float = 6.5, freq_hz: float = 220.0, sample_rate: int = 16000) -> bytes:
    total = int(duration_seconds * sample_rate)
    samples = [
        int(12000 * math.sin(2.0 * math.pi * freq_hz * i / sample_rate))
        for i in range(total)
    ]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(sample_rate)
        writer.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buf.getvalue()


async def _fake_embed(_pcm: bytes, _sr: int) -> list[float]:
    return [1.0, 0.0, 0.0, 0.0]


def _register_org(client: TestClient, email: str, org_name: str) -> tuple[str, dict[str, str]]:
    admin = identity_repository.create_organization_account(
        workspace_type="ENTERPRISE",
        organization_name=org_name,
        departments=["Kỹ thuật"],
        email=email,
        password_hash=hash_password("Password123!"),
        display_name="Manager Demo",
        require_member_approval=False,
        require_voice_enrollment=False,
        role="ADMIN",
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert login.status_code == 200, login.text
    return admin.organization_id, {"Authorization": f"Bearer {login.json()['accessToken']}"}


def test_voice_directory_crud_and_cross_org_isolation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(voice_enrollment_module, "build_http_embedder", lambda *args, **kwargs: _fake_embed)
    client = TestClient(app)

    org_a, headers_a = _register_org(client, "vd-admin-a@example.com", "Org Voice Dir A")
    _org_b, headers_b = _register_org(client, "vd-admin-b@example.com", "Org Voice Dir B")

    wav_bytes = _build_sine_wav(duration_seconds=6.5)

    # 1. Manager A adds a speaker WITHOUT creating any user account
    create_res = client.post(
        "/api/v1/voice-directory",
        headers=headers_a,
        files={"file": ("minh.wav", wav_bytes, "audio/wav")},
        data={"displayName": "Anh Minh (Khách hàng)", "note": "Đối tác dự án"},
    )
    assert create_res.status_code == 201, create_res.text
    created = create_res.json()
    profile_id = created["id"]
    assert created["displayName"] == "Anh Minh (Khách hàng)"
    assert created["note"] == "Đối tác dự án"
    assert created["linkedUserId"] is None
    assert created["sampleAvailable"] is True

    # 2. List in Org A sees it; Org B does NOT see it
    list_a = client.get("/api/v1/voice-directory", headers=headers_a)
    assert list_a.status_code == 200
    assert any(item["id"] == profile_id for item in list_a.json())

    list_b = client.get("/api/v1/voice-directory", headers=headers_b)
    assert list_b.status_code == 200
    assert all(item["id"] != profile_id for item in list_b.json())

    # 3. Play sample works in Org A, blocked (404) in Org B
    sample_a = client.get(f"/api/v1/voice-directory/{profile_id}/sample", headers=headers_a)
    assert sample_a.status_code == 200
    assert sample_a.headers["content-type"].startswith("audio/wav")

    sample_b = client.get(f"/api/v1/voice-directory/{profile_id}/sample", headers=headers_b)
    assert sample_b.status_code == 404

    # 4. Rename works in Org A
    patch_res = client.patch(
        f"/api/v1/voice-directory/{profile_id}",
        headers=headers_a,
        json={"displayName": "Anh Minh - Giám đốc", "note": "Khách hàng VIP"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["displayName"] == "Anh Minh - Giám đốc"

    # 5. Included in org voiceprints for batch & realtime recognition
    import asyncio

    org_profiles = asyncio.run(identity_service.list_organization_voice_profiles(org_a))
    matched = [p for p in org_profiles if p.get("profileId") == profile_id]
    assert len(matched) == 1
    assert matched[0]["displayName"] == "Anh Minh - Giám đốc"
    assert matched[0]["userId"] is None

    # 6. Assign speaker in a meeting using voiceProfileId
    meeting_res = client.post(
        "/api/v1/meetings",
        headers=headers_a,
        json={
            "title": "Họp với khách hàng",
            "anchorDatetime": "2026-12-02T09:00:00Z",
            "operationalMode": "HYBRID_AUDIT",
            "visibility": "ORG_ALL",
        },
    )
    assert meeting_res.status_code == 201
    meeting_id = meeting_res.json()["meetingId"]

    assign_res = client.post(
        f"/api/v1/meetings/{meeting_id}/speakers/SPEAKER_00/assign",
        headers=headers_a,
        json={"voiceProfileId": profile_id},
    )
    assert assign_res.status_code == 200, assign_res.text
    assert assign_res.json()["displayName"] == "Anh Minh - Giám đốc"
    assert assign_res.json()["identitySource"] == "MANUAL"

    # 7. Delete from Voice Directory
    del_res = client.delete(f"/api/v1/voice-directory/{profile_id}", headers=headers_a)
    assert del_res.status_code == 204
    assert client.get(f"/api/v1/voice-directory/{profile_id}/sample", headers=headers_a).status_code == 404


def test_enroll_meeting_speaker_voice_from_recording(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(voice_enrollment_module, "build_http_embedder", lambda *args, **kwargs: _fake_embed)
    client = TestClient(app)
    _org_id, headers = _register_org(client, "vd-enroll-meeting@example.com", "Org Meeting Enroll")

    meeting_res = client.post(
        "/api/v1/meetings",
        headers=headers,
        json={
            "title": "Họp giao ban tuần",
            "anchorDatetime": "2026-12-02T10:00:00Z",
            "operationalMode": "HYBRID_AUDIT",
            "visibility": "ORG_ALL",
        },
    )
    assert meeting_res.status_code == 201
    meeting_id = meeting_res.json()["meetingId"]

    # Process meeting with utterances for SPEAKER_01 spanning 7 seconds
    process_res = client.post(
        f"/api/v1/meetings/{meeting_id}/process",
        headers=headers,
        json={
            "overview": "Trao đổi tiến độ",
            "utterances": [
                {
                    "sourceId": "s1",
                    "startTime": 0.0,
                    "endTime": 7.0,
                    "speakerLabel": "SPEAKER_01",
                    "text": "Chào cả nhóm, tuần này chúng ta hoàn thành xong phần API.",
                }
            ],
            "actionItems": [],
        },
    )
    assert process_res.status_code == 200, process_res.text

    # Store normalized audio asset for the meeting
    wav_bytes = _build_sine_wav(duration_seconds=8.0, freq_hz=260.0)
    object_key = f"meetings/{meeting_id}/normalized.wav"
    object_storage.put(object_key, wav_bytes, content_type="audio/wav")
    from dependencies import meeting_service
    import asyncio

    asyncio.run(
        meeting_service.add_asset(
            meeting_id,
            {
                "assetId": "asset-norm-1",
                "kind": "NORMALIZED_AUDIO",
                "objectKey": object_key,
                "contentType": "audio/wav",
                "byteSize": len(wav_bytes),
                "sha256": "deadbeef",
            },
        )
    )

    enroll_res = client.post(
        f"/api/v1/meetings/{meeting_id}/speakers/SPEAKER_01/enroll-voice",
        headers=headers,
        json={"displayName": "Chị Lan", "note": "Trưởng phòng"},
    )
    assert enroll_res.status_code == 201, enroll_res.text
    enrolled = enroll_res.json()
    assert enrolled["displayName"] == "Chị Lan"
    assert enrolled["sampleAvailable"] is True

    # Meeting speaker is also immediately assigned to Chị Lan
    speakers_res = client.get(f"/api/v1/meetings/{meeting_id}/speakers", headers=headers)
    assert speakers_res.status_code == 200
    sp = next(row for row in speakers_res.json() if row["providerLabel"] == "SPEAKER_01")
    assert sp["displayName"] == "Chị Lan"
    assert sp["identitySource"] == "MANUAL"
