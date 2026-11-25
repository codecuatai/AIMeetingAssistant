"""Kiểm thử API và nghiệp vụ thu âm giọng mẫu, quản lý gán tên và trích xuất từ cuộc họp."""

from __future__ import annotations

import io
import math
import struct
import wave

from fastapi.testclient import TestClient

from dependencies import voice_profile_service
from main import app


def _make_wav(duration_seconds: float, *, amplitude: int = 8000, freq_hz: float = 220.0, sample_rate: int = 16000) -> bytes:
    total = int(duration_seconds * sample_rate)
    samples = [
        int(amplitude * math.sin(2 * math.pi * freq_hz * idx / sample_rate))
        for idx in range(total)
    ]
    pcm = struct.pack(f"<{len(samples)}h", *samples)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm)
    return buf.getvalue()


def _basis(index: int, dims: int = 16) -> list[float]:
    vec = [0.0] * dims
    vec[index % dims] = 1.0
    return vec


def test_voice_enrollment_lifecycle_review_and_audio_stream(monkeypatch) -> None:
    calls: list[int] = []

    async def fake_embed(pcm: bytes, sr: int) -> list[float]:
        calls.append(len(pcm))
        return _basis(0)

    monkeypatch.setattr(voice_profile_service, "_embedder", fake_embed)

    wav = _make_wav(4.5, amplitude=6000)
    with TestClient(app) as client:
        # 1. Nhân viên gửi mẫu thu âm chưa đặt tên -> PENDING_REVIEW
        enrolled = client.post(
            "/api/v1/voice-profiles/enroll",
            content=wav,
            headers={"Content-Type": "audio/wav"},
        )
        assert enrolled.status_code == 201
        profile = enrolled.json()
        assert profile["status"] == "PENDING_REVIEW"
        assert profile["displayName"] is None
        assert profile["sampleCount"] == 1
        assert len(profile["samples"]) == 1
        assert calls
        profile_id = profile["profileId"]
        sample_id = profile["samples"][0]["sampleId"]

        # 2. Quản lý không thể kích hoạt khi chưa gán tên
        bad_activate = client.patch(
            f"/api/v1/voice-profiles/{profile_id}",
            json={"status": "ACTIVE"},
        )
        assert bad_activate.status_code == 422

        # 3. Quản lý nghe lại audio mẫu
        audio_res = client.get(f"/api/v1/voice-profiles/{profile_id}/samples/{sample_id}/audio")
        assert audio_res.status_code == 200
        assert audio_res.headers["content-type"].startswith("audio/wav")
        assert audio_res.content[:4] == b"RIFF"

        # 4. Quản lý gán tên và kích hoạt
        activated = client.patch(
            f"/api/v1/voice-profiles/{profile_id}",
            json={"displayName": "Nguyễn Văn An", "department": "Kỹ thuật", "status": "ACTIVE"},
        )
        assert activated.status_code == 200
        assert activated.json()["status"] == "ACTIVE"
        assert activated.json()["displayName"] == "Nguyễn Văn An"
        assert activated.json()["reviewedAt"] is not None

        # 5. Bổ sung thêm mẫu giọng thứ 2 -> sampleCount tăng lên 2
        extra_wav = _make_wav(3.6, amplitude=7000)
        added = client.post(
            f"/api/v1/voice-profiles/{profile_id}/samples",
            content=extra_wav,
            headers={"Content-Type": "audio/wav"},
        )
        assert added.status_code == 201
        assert added.json()["sampleCount"] == 2

        # 6. Lọc danh bạ theo trạng thái và từ khóa
        listed = client.get("/api/v1/voice-profiles", params={"status": "ACTIVE", "search": "An"})
        assert listed.status_code == 200
        assert any(item["profileId"] == profile_id for item in listed.json()["items"])

        # 7. Xóa 1 mẫu và kiểm tra còn 1 mẫu
        removed_sample = client.delete(f"/api/v1/voice-profiles/{profile_id}/samples/{sample_id}")
        assert removed_sample.status_code == 200
        assert removed_sample.json()["sampleCount"] == 1

        # 8. Xóa toàn bộ hồ sơ
        deleted = client.delete(f"/api/v1/voice-profiles/{profile_id}")
        assert deleted.status_code == 204
        assert client.get(f"/api/v1/voice-profiles/{profile_id}").status_code == 404


def test_rejects_too_short_or_silent_voice_sample(monkeypatch) -> None:
    async def fake_embed(pcm: bytes, sr: int) -> list[float]:
        return _basis(0)

    monkeypatch.setattr(voice_profile_service, "_embedder", fake_embed)

    short_wav = _make_wav(1.0, amplitude=6000)
    silent_wav = _make_wav(4.0, amplitude=0)
    with TestClient(app) as client:
        res_short = client.post("/api/v1/voice-profiles/enroll", content=short_wav)
        assert res_short.status_code == 422

        res_silent = client.post("/api/v1/voice-profiles/enroll", content=silent_wav)
        assert res_silent.status_code == 422


def test_enroll_speaker_from_meeting_updates_transcript_identity(monkeypatch) -> None:
    async def fake_embed(pcm: bytes, sr: int) -> list[float]:
        return _basis(3)

    monkeypatch.setattr(voice_profile_service, "_embedder", fake_embed)

    meeting_wav = _make_wav(6.0, amplitude=7000)
    with TestClient(app) as client:
        created = client.post(
            "/api/v1/meetings",
            json={"title": "Weekly Sync", "anchorDatetime": "2026-11-24T10:00:00+07:00"},
        )
        assert created.status_code == 201
        meeting_id = created.json()["meetingId"]

        upload = client.post(
            f"/api/v1/meetings/{meeting_id}/assets",
            content=meeting_wav,
            headers={"Content-Type": "audio/wav", "X-Filename": "meeting.wav"},
        )
        assert upload.status_code == 201

        processed = client.post(
            f"/api/v1/meetings/{meeting_id}/process",
            json={
                "utterances": [
                    {
                        "sourceId": "s1",
                        "startTime": 0.0,
                        "endTime": 4.0,
                        "speakerLabel": "SPEAKER_01",
                        "text": "Chốt lịch phát hành vào thứ Sáu.",
                    }
                ]
            },
        )
        assert processed.status_code == 200

        enrolled = client.post(
            f"/api/v1/meetings/{meeting_id}/speakers/SPEAKER_01/enroll",
            json={"displayName": "Trần Minh", "department": "Sản phẩm", "activateImmediately": True},
        )
        assert enrolled.status_code == 200
        body = enrolled.json()
        assert body["profile"]["displayName"] == "Trần Minh"
        assert body["profile"]["status"] == "ACTIVE"
        assert body["updatedUtterances"] == 1

        transcript = client.get(f"/api/v1/meetings/{meeting_id}/transcript").json()["utterances"]
        assert transcript[0]["speakerLabel"] == "SPEAKER_01"
        assert transcript[0]["displayName"] == "Trần Minh"
        assert transcript[0]["identitySource"] == "MANUAL"

        # Cleanup created profile
        client.delete(f"/api/v1/voice-profiles/{body['profile']['profileId']}")
