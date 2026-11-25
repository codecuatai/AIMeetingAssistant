"""Kiểm thử đối sánh 1-1 cụm giọng trong cuộc họp với danh bạ giọng nói đã đăng ký."""

from __future__ import annotations

from pipelines.speaker_diarization.acoustic import match_speakers_to_profiles


def _row(source_id: str, start: float, end: float, label: str, **extra):
    return {
        "sourceId": source_id,
        "startTime": start,
        "endTime": end,
        "speakerLabel": label,
        "text": f"Nội dung {source_id}",
        **extra,
    }


def test_matches_enrolled_employees_one_to_one_and_preserves_unknown():
    rows = [
        _row("s1", 0.0, 4.0, "SPEAKER_01"),
        _row("s2", 5.0, 9.0, "SPEAKER_01"),
        _row("s3", 10.0, 14.0, "SPEAKER_02"),
        _row("s4", 15.0, 19.0, "SPEAKER_03"),
    ]
    enrolled = [
        {"profileId": "vp-1", "displayName": "Nguyễn Văn An", "centroid": [1.0, 0.0, 0.0, 0.0]},
        {"profileId": "vp-2", "displayName": "Lê Thị Chi", "centroid": [0.0, 1.0, 0.0, 0.0]},
    ]

    def embedding(start: float, end: float):
        if start < 9.5:
            return [0.95, 0.05, 0.0, 0.0]  # SPEAKER_01 -> An
        if start < 14.5:
            return [0.0, 0.0, 1.0, 0.0]  # SPEAKER_02 -> Người lạ
        return [0.0, 0.96, 0.04, 0.0]  # SPEAKER_03 -> Chi

    updated, audit = match_speakers_to_profiles(rows, embedding, enrolled)
    assert audit["status"] == "completed"
    assert updated[0]["displayName"] == "Nguyễn Văn An"
    assert updated[0]["voiceProfileId"] == "vp-1"
    assert updated[0]["identitySource"] == "AUTO_VOICE_MATCH"
    assert updated[1]["displayName"] == "Nguyễn Văn An"
    assert "displayName" not in updated[2]  # Người lạ giữ nguyên ẩn danh
    assert updated[3]["displayName"] == "Lê Thị Chi"
    assert updated[3]["voiceProfileId"] == "vp-2"


def test_prevents_two_clusters_from_claiming_same_employee_and_respects_manual():
    rows = [
        _row("s1", 0.0, 4.0, "SPEAKER_01"),
        _row("s2", 5.0, 9.0, "SPEAKER_02"),
        _row("s3", 10.0, 14.0, "SPEAKER_03", displayName="Tên Đã Chốt", identitySource="MANUAL"),
    ]
    enrolled = [
        {"profileId": "vp-1", "displayName": "Nguyễn Văn An", "centroid": [1.0, 0.0, 0.0, 0.0]},
    ]

    def embedding(start: float, end: float):
        if start < 4.5:
            return [0.95, 0.05, 0.0, 0.0]  # Rất khớp An
        if start < 9.5:
            return [0.60, 0.80, 0.0, 0.0]  # Cũng hơi khớp An (> 0.48), nhưng kém SPEAKER_01
        return [1.0, 0.0, 0.0, 0.0]

    updated, audit = match_speakers_to_profiles(rows, embedding, enrolled)
    assert updated[0]["displayName"] == "Nguyễn Văn An"
    assert "displayName" not in updated[1]  # Không được gán trùng vp-1 cho SPEAKER_02
    assert updated[2]["displayName"] == "Tên Đã Chốt"
    assert updated[2]["identitySource"] == "MANUAL"
    assert len(audit["matches"]) == 1
