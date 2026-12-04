"""Kiểm thử API đăng ký giọng nói (Voice Enrollment) và gán danh tính speaker trong cuộc họp."""

from __future__ import annotations

import io
import math
import struct
import wave

import pytest
from fastapi.testclient import TestClient

from core.config import settings
from dependencies import identity_service, object_storage
from main import app
from modules.voice import enrollment as voice_enrollment


@pytest.fixture(autouse=True)
def _enable_public_reg_for_voice_enrollment_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "public_registration_enabled", True)


def _make_wav(duration_seconds: float, *, amplitude: int = 8000, sample_rate: int = 16_000) -> bytes:
    """Sinh WAV PCM16 mono 16kHz dạng sóng sin chuẩn phục vụ test."""
    count = int(duration_seconds * sample_rate)
    samples = [
        int(amplitude * math.sin(2.0 * math.pi * 440.0 * idx / sample_rate))
        for idx in range(count)
    ]
    pcm = struct.pack(f"<{count}h", *samples)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(sample_rate)
        writer.writeframes(pcm)
    return buf.getvalue()


def _setup_enterprise_member(client: TestClient, *, suffix: str) -> tuple[dict, dict, str]:
    org = client.post(
        "/api/v1/auth/register-organization",
        json={
            "workspaceType": "ENTERPRISE",
            "organizationName": f"Enterprise Voice {suffix}",
            "departments": ["Ban CNTT"],
            "adminEmail": f"admin.voice.{suffix}@corp.local",
            "password": "AdminPassword123!",
            "displayName": "Admin Voice",
        },
    ).json()
    admin_headers = {"Authorization": f"Bearer {org['accessToken']}"}
    dept_id = client.get("/api/v1/org/departments", headers=admin_headers).json()[0]["id"]
    member = client.post(
        "/api/v1/auth/register-member",
        json={
            "companyCode": org["user"]["companyCode"],
            "departmentId": dept_id,
            "email": f"nv.voice.{suffix}@corp.local",
            "password": "MemberPassword123!",
            "displayName": "Nguyễn Văn A",
        },
    ).json()
    return org, member, dept_id


def test_voice_enrollment_gates_meetings_and_unblocks_after_upload(monkeypatch) -> None:
    """Nhân viên doanh nghiệp phải hoàn tất thu mẫu giọng nói mới được truy cập cuộc họp."""
    unit_vec = [0.0] * 256
    unit_vec[0] = 1.0

    async def fake_embed(_pcm: bytes, _rate: int) -> list[float]:
        return list(unit_vec)

    monkeypatch.setattr(voice_enrollment, "build_http_embedder", lambda *_a, **_kw: fake_embed)

    with TestClient(app) as client:
        org, member, _ = _setup_enterprise_member(client, suffix="gate")
        admin_headers = {"Authorization": f"Bearer {org['accessToken']}"}
        member_headers = {"Authorization": f"Bearer {member['accessToken']}"}

        # Đang PENDING -> bị chặn 403 MEMBERSHIP_PENDING
        pending_resp = client.get("/api/v1/meetings", headers=member_headers)
        assert pending_resp.status_code == 403
        assert pending_resp.json()["detail"]["code"] == "MEMBERSHIP_PENDING"

        # Được phép xem trạng thái voice profile ngay cả khi đang PENDING
        vp_before = client.get("/api/v1/users/me/voice-profile", headers=member_headers)
        assert vp_before.status_code == 200
        assert vp_before.json()["enrolled"] is False
        assert vp_before.json()["voiceEnrollmentRequired"] is True

        # Admin duyệt -> ACTIVE nhưng chưa thu mẫu giọng nói -> 403 VOICE_ENROLLMENT_REQUIRED
        approve = client.post(f"/api/v1/org/members/{member['user']['id']}/approve", headers=admin_headers)
        assert approve.status_code == 200
        blocked = client.get("/api/v1/meetings", headers=member_headers)
        assert blocked.status_code == 403
        assert blocked.json()["detail"]["code"] == "VOICE_ENROLLMENT_REQUIRED"

        # Upload mẫu WAV 8 giây hợp lệ -> lưu thành công, không lộ raw embedding
        wav_bytes = _make_wav(8.0)
        enrolled = client.post(
            "/api/v1/users/me/voice-profile",
            content=wav_bytes,
            headers={**member_headers, "Content-Type": "audio/wav"},
        )
        assert enrolled.status_code == 201, enrolled.text
        data = enrolled.json()
        assert data["enrolled"] is True
        assert data["sampleDurationSeconds"] == 8.0
        assert "embedding" not in data

        # Kiểm tra file WAV chuẩn hóa đã được lưu vào object storage
        object_key = f"voice-samples/{member['user']['organizationId']}/{member['user']['id']}.wav"
        assert object_storage.get(object_key)[:4] == b"RIFF"

        # /auth/me cập nhật voiceEnrollmentCompleted=True và mở khóa /meetings
        me = client.get("/api/v1/auth/me", headers=member_headers).json()
        assert me["voiceEnrollmentCompleted"] is True
        assert client.get("/api/v1/meetings", headers=member_headers).status_code == 200

        # Xóa hồ sơ giọng nói -> 204 và chặn lại /meetings cho đến khi thu lại
        deleted = client.delete("/api/v1/users/me/voice-profile", headers=member_headers)
        assert deleted.status_code == 204
        assert client.get("/api/v1/users/me/voice-profile", headers=member_headers).json()["enrolled"] is False
        assert client.get("/api/v1/meetings", headers=member_headers).status_code == 403


def test_voice_enrollment_rejects_short_quiet_and_inconsistent_audio(monkeypatch) -> None:
    """Từ chối mẫu âm thanh rỗng, quá ngắn, quá nhỏ hoặc lẫn nhiều giọng."""
    with TestClient(app) as client:
        _, member, _ = _setup_enterprise_member(client, suffix="validation")
        headers = {"Authorization": f"Bearer {member['accessToken']}"}

        # Rỗng
        empty = client.post("/api/v1/users/me/voice-profile", content=b"", headers={**headers, "Content-Type": "audio/wav"})
        assert empty.status_code == 422
        assert empty.json()["detail"]["code"] == "VOICE_SAMPLE_EMPTY"

        # Quá ngắn (2 giây < 5 giây)
        short = client.post(
            "/api/v1/users/me/voice-profile",
            content=_make_wav(2.0),
            headers={**headers, "Content-Type": "audio/wav"},
        )
        assert short.status_code == 422
        assert short.json()["detail"]["code"] == "VOICE_SAMPLE_TOO_SHORT"

        # Quá nhỏ / im lặng
        quiet = client.post(
            "/api/v1/users/me/voice-profile",
            content=_make_wav(6.0, amplitude=10),
            headers={**headers, "Content-Type": "audio/wav"},
        )
        assert quiet.status_code == 422
        assert quiet.json()["detail"]["code"] == "VOICE_SAMPLE_TOO_QUIET"

        # Hai cửa sổ trả về 2 vector trực giao (lẫn nhiều người nói)
        calls = {"idx": 0}

        async def orthogonal_embed(_pcm: bytes, _rate: int) -> list[float]:
            vec = [0.0] * 256
            vec[calls["idx"] % 256] = 1.0
            calls["idx"] += 1
            return vec

        monkeypatch.setattr(voice_enrollment, "build_http_embedder", lambda *_a, **_kw: orthogonal_embed)
        inconsistent = client.post(
            "/api/v1/users/me/voice-profile",
            content=_make_wav(6.0),
            headers={**headers, "Content-Type": "audio/wav"},
        )
        assert inconsistent.status_code == 422
        assert inconsistent.json()["detail"]["code"] == "VOICE_SAMPLE_INCONSISTENT"


def test_voice_enrollment_accepts_multipart_upload(monkeypatch) -> None:
    """Hỗ trợ upload mẫu giọng nói dạng multipart/form-data từ trình duyệt."""
    vec = [0.0] * 256
    vec[3] = 1.0

    async def fake_embed(_pcm: bytes, _rate: int) -> list[float]:
        return list(vec)

    monkeypatch.setattr(voice_enrollment, "build_http_embedder", lambda *_a, **_kw: fake_embed)
    with TestClient(app) as client:
        _, member, _ = _setup_enterprise_member(client, suffix="multipart")
        headers = {"Authorization": f"Bearer {member['accessToken']}"}
        resp = client.post(
            "/api/v1/users/me/voice-profile",
            files={"file": ("voice.wav", _make_wav(6.0), "audio/wav")},
            headers=headers,
        )
        assert resp.status_code == 201, resp.text
        assert resp.json()["enrolled"] is True


def test_voice_enrollment_trims_silence_and_rejects_mostly_silent_audio(monkeypatch) -> None:
    """Lọc bỏ khoảng lặng đầu/cuối khi trích embedding và từ chối file có phần tiếng nói < 3 giây."""
    seen_lengths: list[int] = []

    async def capture_embed(pcm: bytes, _rate: int) -> list[float]:
        seen_lengths.append(len(pcm))
        vec = [0.0] * 256
        vec[1] = 1.0
        return vec

    monkeypatch.setattr(voice_enrollment, "build_http_embedder", lambda *_a, **_kw: capture_embed)

    def _wav_with_silence(lead_s: float, voice_s: float, trail_s: float, sample_rate: int = 16_000) -> bytes:
        lead = [0] * int(lead_s * sample_rate)
        voice = [
            int(8000 * math.sin(2.0 * math.pi * 440.0 * idx / sample_rate))
            for idx in range(int(voice_s * sample_rate))
        ]
        trail = [0] * int(trail_s * sample_rate)
        samples = lead + voice + trail
        buf = io.BytesIO()
        with wave.open(buf, "wb") as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(sample_rate)
            writer.writeframes(struct.pack(f"<{len(samples)}h", *samples))
        return buf.getvalue()

    with TestClient(app) as client:
        _, member, _ = _setup_enterprise_member(client, suffix="silence")
        headers = {"Authorization": f"Bearer {member['accessToken']}"}

        # Tổng 6s nhưng chỉ có 1.5s tiếng nói -> bị từ chối VOICE_SAMPLE_TOO_SHORT
        mostly_silent = client.post(
            "/api/v1/users/me/voice-profile",
            content=_wav_with_silence(2.5, 1.5, 2.0),
            headers={**headers, "Content-Type": "audio/wav"},
        )
        assert mostly_silent.status_code == 422
        assert mostly_silent.json()["detail"]["code"] == "VOICE_SAMPLE_TOO_SHORT"

        # Tổng 8s gồm 2s im lặng + 4s tiếng nói + 2s im lặng -> thành công và chỉ gửi phần có tiếng nói cho embedder
        padded_valid = client.post(
            "/api/v1/users/me/voice-profile",
            content=_wav_with_silence(2.0, 4.0, 2.0),
            headers={**headers, "Content-Type": "audio/wav"},
        )
        assert padded_valid.status_code == 201, padded_valid.text
        assert seen_lengths and max(seen_lengths) <= int(4.2 * 16_000 * 2)


def test_meeting_speakers_list_and_manual_assign() -> None:
    """Cho phép liệt kê speaker và gán thủ công SPEAKER_01 sang nhân viên cùng doanh nghiệp."""
    with TestClient(app) as client:
        org, member, _ = _setup_enterprise_member(client, suffix="assign")
        other_org, other_member, _ = _setup_enterprise_member(client, suffix="other")
        admin_headers = {"Authorization": f"Bearer {org['accessToken']}"}

        meeting_id = client.post(
            "/api/v1/meetings",
            json={"title": "Họp gán speaker", "anchorDatetime": "2026-11-24T10:00:00Z"},
            headers=admin_headers,
        ).json()["meetingId"]
        client.post(
            f"/api/v1/meetings/{meeting_id}/process",
            json={
                "utterances": [
                    {
                        "sourceId": "s1",
                        "startTime": 0,
                        "endTime": 5,
                        "speakerLabel": "SPEAKER_01",
                        "text": "Chào mọi người, bắt đầu cuộc họp.",
                    }
                ]
            },
            headers=admin_headers,
        )

        # Không được gán user thuộc doanh nghiệp khác -> 422
        cross = client.post(
            f"/api/v1/meetings/{meeting_id}/speakers/SPEAKER_01/assign",
            json={"userId": other_member["user"]["id"]},
            headers=admin_headers,
        )
        assert cross.status_code == 422
        assert cross.json()["detail"]["code"] == "MEMBER_NOT_FOUND"

        # Gán nhân viên cùng doanh nghiệp -> 200 và tự lấy displayName
        assigned = client.post(
            f"/api/v1/meetings/{meeting_id}/speakers/SPEAKER_01/assign",
            json={"userId": member["user"]["id"]},
            headers=admin_headers,
        )
        assert assigned.status_code == 200, assigned.text
        assert assigned.json()["displayName"] == "Nguyễn Văn A"
        assert assigned.json()["identitySource"] == "MANUAL"

        speakers = client.get(f"/api/v1/meetings/{meeting_id}/speakers", headers=admin_headers).json()
        assert speakers[0]["userId"] == member["user"]["id"]
        transcript = client.get(f"/api/v1/meetings/{meeting_id}/transcript", headers=admin_headers).json()
        assert transcript["utterances"][0]["speakerDisplayName"] == "Nguyễn Văn A"
        assert transcript["utterances"][0]["identitySource"] == "MANUAL"


def test_list_organization_voice_profiles_is_org_scoped_and_independent_of_admin(monkeypatch) -> None:
    """Admin không có voiceprint mở họp vẫn truy vấn được toàn bộ voiceprint ACTIVE của đúng doanh nghiệp."""
    import asyncio

    vectors: dict[str, list[float]] = {
        "tai": [1.0] + [0.0] * 255,
        "linh": [0.0, 1.0] + [0.0] * 254,
        "pending": [0.0, 0.0, 1.0] + [0.0] * 253,
        "other": [0.0, 0.0, 0.0, 1.0] + [0.0] * 252,
    }
    current_key = {"name": "tai"}

    async def fake_embed(_pcm: bytes, _rate: int) -> list[float]:
        return list(vectors[current_key["name"]])

    monkeypatch.setattr(voice_enrollment, "build_http_embedder", lambda *_a, **_kw: fake_embed)

    with TestClient(app) as client:
        org_abc, member_tai, dept_id = _setup_enterprise_member(client, suffix="orgscope-abc")
        org_other, member_other, _ = _setup_enterprise_member(client, suffix="orgscope-other")
        admin_abc = {"Authorization": f"Bearer {org_abc['accessToken']}"}
        admin_other = {"Authorization": f"Bearer {org_other['accessToken']}"}

        # Thêm nhân viên 2 (gia linh) và nhân viên 3 (pending) vào cùng công ty ABC
        member_linh = client.post(
            "/api/v1/auth/register-member",
            json={
                "companyCode": org_abc["user"]["companyCode"],
                "departmentId": dept_id,
                "email": "gialinh.orgscope@corp.local",
                "password": "MemberPassword123!",
                "displayName": "Gia Linh",
            },
        ).json()
        member_pending = client.post(
            "/api/v1/auth/register-member",
            json={
                "companyCode": org_abc["user"]["companyCode"],
                "departmentId": dept_id,
                "email": "pending.orgscope@corp.local",
                "password": "MemberPassword123!",
                "displayName": "Chưa Duyệt",
            },
        ).json()

        # Duyệt tài khoản ACTIVE cho Văn Tài, Gia Linh và thành viên công ty khác; giữ member_pending ở PENDING
        assert client.post(f"/api/v1/org/members/{member_tai['user']['id']}/approve", headers=admin_abc).status_code == 200
        assert client.post(f"/api/v1/org/members/{member_linh['user']['id']}/approve", headers=admin_abc).status_code == 200
        assert client.post(f"/api/v1/org/members/{member_other['user']['id']}/approve", headers=admin_other).status_code == 200

        # Enroll giọng cho cả 4 nhân viên (Admin không enroll!)
        for key, member_payload in [
            ("tai", member_tai),
            ("linh", member_linh),
            ("pending", member_pending),
            ("other", member_other),
        ]:
            current_key["name"] = key
            resp = client.post(
                "/api/v1/users/me/voice-profile",
                content=_make_wav(6.0),
                headers={"Authorization": f"Bearer {member_payload['accessToken']}", "Content-Type": "audio/wav"},
            )
            assert resp.status_code == 201, resp.text

        # Truy vấn danh sách voiceprint của công ty ABC -> chỉ gồm Văn Tài + Gia Linh (ACTIVE), không có Pending hay công ty khác!
        profiles = asyncio.run(
            identity_service.list_organization_voice_profiles(org_abc["user"]["organizationId"])
        )
        returned_ids = {item["userId"] for item in profiles}
        assert returned_ids == {member_tai["user"]["id"], member_linh["user"]["id"]}
        assert member_pending["user"]["id"] not in returned_ids
        assert member_other["user"]["id"] not in returned_ids


def test_admin_voice_sample_playback_collision_warnings_audit_and_reset(monkeypatch) -> None:
    """Admin nghe mẫu giọng nội bộ có audit + no-store, thấy cảnh báo trùng giọng và yêu cầu thu lại."""
    from dependencies import identity_repository

    vectors: dict[str, list[float]] = {
        "a": [0.99, 0.14] + [0.0] * 254,
        "b_similar": [0.98, 0.19] + [0.0] * 254,  # cosine > 0.99 với a -> phải cảnh báo trùng giọng
        "other_same": [0.99, 0.14] + [0.0] * 254,  # khác doanh nghiệp -> KHÔNG được cảnh báo chéo
    }
    current = {"key": "a"}

    async def fake_embed(_pcm: bytes, _rate: int) -> list[float]:
        return list(vectors[current["key"]])

    monkeypatch.setattr(voice_enrollment, "build_http_embedder", lambda *_a, **_kw: fake_embed)

    with TestClient(app) as client:
        org_a, member_a, dept_a = _setup_enterprise_member(client, suffix="qa-a")
        org_b, member_b, _ = _setup_enterprise_member(client, suffix="qa-b")
        admin_a = {"Authorization": f"Bearer {org_a['accessToken']}"}
        admin_b = {"Authorization": f"Bearer {org_b['accessToken']}"}

        # Thêm nhân viên thứ 2 vào công ty A
        member_a2 = client.post(
            "/api/v1/auth/register-member",
            json={
                "companyCode": org_a["user"]["companyCode"],
                "departmentId": dept_a,
                "email": "nv2.qa.a@corp.local",
                "password": "MemberPassword123!",
                "displayName": "Trần Văn B",
            },
        ).json()

        # Duyệt nhân viên A và A2, B
        assert client.post(f"/api/v1/org/members/{member_a['user']['id']}/approve", headers=admin_a).status_code == 200
        assert client.post(f"/api/v1/org/members/{member_a2['user']['id']}/approve", headers=admin_a).status_code == 200
        assert client.post(f"/api/v1/org/members/{member_b['user']['id']}/approve", headers=admin_b).status_code == 200

        # Enroll mẫu 8.5s (GOOD) cho A, 6.0s (SHORT) gần giống giọng A cho A2, và giọng giống A cho B ở công ty khác
        for key, m_payload, dur in [
            ("a", member_a, 8.5),
            ("b_similar", member_a2, 6.0),
            ("other_same", member_b, 8.5),
        ]:
            current["key"] = key
            up = client.post(
                "/api/v1/users/me/voice-profile",
                content=_make_wav(dur),
                headers={"Authorization": f"Bearer {m_payload['accessToken']}", "Content-Type": "audio/wav"},
            )
            assert up.status_code == 201, up.text

        # Kiểm tra GET /api/v1/org/members có chất lượng mẫu, cảnh báo trùng giọng nội bộ và không lộ embedding
        members_a = client.get("/api/v1/org/members", headers=admin_a).json()
        row_a = next(m for m in members_a if m["userId"] == member_a["user"]["id"])
        row_a2 = next(m for m in members_a if m["userId"] == member_a2["user"]["id"])
        assert "embedding" not in row_a
        assert row_a["voiceSampleAvailable"] is True
        assert row_a["voiceSampleQuality"] == "GOOD"
        assert row_a2["voiceSampleQuality"] == "SHORT"
        assert any(w["userId"] == member_a2["user"]["id"] for w in row_a["voiceCollisionWarnings"])
        assert not any(w["userId"] == member_b["user"]["id"] for w in row_a["voiceCollisionWarnings"])

        # Nhân viên thường không được nghe mẫu -> 403
        member_a_headers = {"Authorization": f"Bearer {member_a['accessToken']}"}
        assert (
            client.get(f"/api/v1/org/members/{member_a2['user']['id']}/voice-sample", headers=member_a_headers).status_code
            == 403
        )
        # Admin công ty B không được nghe mẫu của công ty A -> 404
        assert (
            client.get(f"/api/v1/org/members/{member_a['user']['id']}/voice-sample", headers=admin_b).status_code
            == 404
        )

        # Admin công ty A nghe mẫu của nhân viên A -> 200 audio/wav + no-store + ghi audit VOICE_SAMPLE_ACCESSED
        audio_resp = client.get(f"/api/v1/org/members/{member_a['user']['id']}/voice-sample", headers=admin_a)
        assert audio_resp.status_code == 200
        assert audio_resp.headers["content-type"] == "audio/wav"
        assert "no-store" in audio_resp.headers["cache-control"]
        assert audio_resp.content[:4] == b"RIFF"

        # Admin yêu cầu nhân viên A2 thu lại mẫu -> xóa DB & S3, chặn truy cập meetings cho đến khi thu lại
        reset_resp = client.post(
            f"/api/v1/org/members/{member_a2['user']['id']}/voice-profile/reset",
            json={"reason": "Mẫu trùng giọng, vui lòng thu lại"},
            headers=admin_a,
        )
        assert reset_resp.status_code == 200
        assert reset_resp.json()["voiceEnrollmentCompleted"] is False
        assert reset_resp.json()["voiceSampleQuality"] == "MISSING"

        # Nghe lại sau khi reset -> 404 VOICE_SAMPLE_NOT_FOUND
        after_reset_audio = client.get(f"/api/v1/org/members/{member_a2['user']['id']}/voice-sample", headers=admin_a)
        assert after_reset_audio.status_code == 404

        # Nhân viên A2 bị đưa về yêu cầu thu lại giọng nói khi gọi /meetings
        member_a2_headers = {"Authorization": f"Bearer {member_a2['accessToken']}"}
        blocked = client.get("/api/v1/meetings", headers=member_a2_headers)
        assert blocked.status_code == 403
        assert blocked.json()["detail"]["code"] == "VOICE_ENROLLMENT_REQUIRED"

        # Xác nhận audit events đã ghi đủ VOICE_SAMPLE_ACCESSED và VOICE_PROFILE_RESET
        audit_events = getattr(identity_repository, "_audit_events", [])
        assert any(
            ev["eventType"] == "VOICE_SAMPLE_ACCESSED" and ev["payload"]["targetUserId"] == member_a["user"]["id"]
            for ev in audit_events
        )
        assert any(
            ev["eventType"] == "VOICE_PROFILE_RESET"
            and ev["payload"]["targetUserId"] == member_a2["user"]["id"]
            and ev["payload"]["reason"] == "Mẫu trùng giọng, vui lòng thu lại"
            for ev in audit_events
        )
