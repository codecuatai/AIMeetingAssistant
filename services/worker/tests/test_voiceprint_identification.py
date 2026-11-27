"""Kiểm thử đối chiếu vector giọng nói (voiceprint identification) trong worker pipeline."""

from __future__ import annotations

import io
import json
import math
import struct
import wave

from pipelines.speaker_diarization import identification
from pipelines.speaker_diarization.identification import (
    VoiceprintCandidate,
    identify_audio_speakers,
    identify_speakers_from_embeddings,
    split_long_turns_by_voiceprints_from_embeddings,
)


def _row(source_id: str, start: float, end: float, label: str) -> dict[str, object]:
    return {
        "sourceId": source_id,
        "startTime": start,
        "endTime": end,
        "speakerLabel": label,
        "text": source_id,
    }


def _make_wav(duration_seconds: float, sample_rate: int = 16_000) -> bytes:
    count = int(duration_seconds * sample_rate)
    samples = [int(6000 * math.sin(2.0 * math.pi * 440.0 * idx / sample_rate)) for idx in range(count)]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(sample_rate)
        writer.writeframes(struct.pack(f"<{count}h", *samples))
    return buf.getvalue()


def test_identifies_enrolled_employees_across_swapped_speaker_labels() -> None:
    """Tự nhận diện đúng nhân viên dù thứ tự SPEAKER_01/SPEAKER_02 thay đổi giữa các cuộc họp."""
    candidates = [
        VoiceprintCandidate(user_id="u-an", display_name="Nguyễn An", embedding=[1.0, 0.0, 0.0, 0.0]),
        VoiceprintCandidate(user_id="u-binh", display_name="Trần Bình", embedding=[0.0, 1.0, 0.0, 0.0]),
    ]
    rows = [
        _row("s1", 0.0, 6.0, "SPEAKER_01"),
        _row("s2", 7.0, 13.0, "SPEAKER_02"),
        _row("s3", 14.0, 20.0, "SPEAKER_01"),
    ]

    def fake_embedding(start: float, _end: float) -> list[float]:
        # SPEAKER_01 (0-6s, 14-20s) nói giọng Trần Bình; SPEAKER_02 (7-13s) nói giọng Nguyễn An.
        if 6.5 <= start <= 13.5:
            return [0.98, 0.1, 0.0, 0.0]
        return [0.05, 0.99, 0.0, 0.0]

    matches, audit = identify_speakers_from_embeddings(rows, fake_embedding, candidates)
    assert audit["status"] == "completed"
    assert matches["SPEAKER_01"].user_id == "u-binh"
    assert matches["SPEAKER_01"].display_name == "Trần Bình"
    assert matches["SPEAKER_01"].identity_source == "AUTO_VOICEPRINT"
    assert matches["SPEAKER_02"].user_id == "u-an"
    assert matches["SPEAKER_02"].display_name == "Nguyễn An"


def test_guest_or_ambiguous_voice_remains_unassigned() -> None:
    """Giọng khách ngoài hoặc điểm gần hai nhân viên phải giữ UNASSIGNED thay vì gán nhầm."""
    candidates = [
        VoiceprintCandidate(user_id="u-an", display_name="Nguyễn An", embedding=[1.0, 0.0, 0.0, 0.0]),
        VoiceprintCandidate(user_id="u-binh", display_name="Trần Bình", embedding=[0.0, 1.0, 0.0, 0.0]),
    ]
    rows = [
        _row("s1", 0.0, 6.0, "SPEAKER_01"),  # Khách ngoài (trục thứ 3)
        _row("s2", 7.0, 13.0, "SPEAKER_02"),  # Giọng ở giữa An và Bình (margin nhỏ)
    ]

    def fake_embedding(start: float, _end: float) -> list[float]:
        if start < 6.5:
            return [0.0, 0.0, 1.0, 0.0]
        return [0.72, 0.69, 0.0, 0.0]

    matches, audit = identify_speakers_from_embeddings(rows, fake_embedding, candidates)
    assert matches["SPEAKER_01"].user_id is None
    assert matches["SPEAKER_01"].identity_source == "UNASSIGNED"
    assert matches["SPEAKER_02"].user_id is None
    assert matches["SPEAKER_02"].identity_source == "UNASSIGNED"
    assert audit["matched"] == []


def test_prevents_assigning_same_employee_to_two_speaker_labels() -> None:
    """Nếu hai nhãn tạm cùng khớp một nhân viên, chỉ gán cho nhãn có điểm cao hơn."""
    candidates = [
        VoiceprintCandidate(user_id="u-an", display_name="Nguyễn An", embedding=[1.0, 0.0, 0.0]),
    ]
    rows = [
        _row("s1", 0.0, 6.0, "SPEAKER_01"),
        _row("s2", 7.0, 13.0, "SPEAKER_02"),
    ]

    def fake_embedding(start: float, _end: float) -> list[float]:
        return [0.99, 0.05, 0.0] if start < 6.5 else [0.80, 0.60, 0.0]

    matches, _ = identify_speakers_from_embeddings(rows, fake_embedding, candidates)
    assert matches["SPEAKER_01"].user_id == "u-an"
    assert matches["SPEAKER_02"].user_id is None
    assert matches["SPEAKER_02"].identity_source == "UNASSIGNED"


def test_identify_audio_speakers_uses_http_embedder_without_loading_local_model(monkeypatch) -> None:
    """Ưu tiên gọi speaker-embed HTTP khi có embed_url, không tải model PyTorch cục bộ."""
    monkeypatch.setattr(
        identification,
        "_inference",
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("must not load local WeSpeaker")),
    )

    class _FakeResp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def read(self) -> bytes:
            return json.dumps({"embedding": [1.0, 0.0, 0.0, 0.0]}).encode("utf-8")

    monkeypatch.setattr(identification.request, "urlopen", lambda _req, timeout=5.0: _FakeResp())
    candidates = [
        VoiceprintCandidate(user_id="u-an", display_name="Nguyễn An", embedding=[1.0, 0.0, 0.0, 0.0]),
    ]
    rows = [_row("s1", 0.0, 6.0, "SPEAKER_01")]
    matches, audit = identify_audio_speakers(
        rows,
        _make_wav(7.0),
        candidates,
        embed_url="http://speaker-embed:8770",
    )
    assert audit["status"] == "completed"
    assert matches["SPEAKER_01"].user_id == "u-an"
    assert matches["SPEAKER_01"].display_name == "Nguyễn An"


def test_multi_window_centroid_survives_noisy_midpoint_and_short_segment() -> None:
    """Đoạn dài >= 8s có 1 cửa sổ giữa bị nhiễu vẫn nhận diện đúng nhờ 2 cửa sổ còn lại nhất quán."""
    candidates = [
        VoiceprintCandidate(user_id="u-tai", display_name="văn tài", embedding=[1.0, 0.0, 0.0, 0.0]),
        VoiceprintCandidate(user_id="u-linh", display_name="gia linh", embedding=[0.0, 1.0, 0.0, 0.0]),
    ]
    rows = [
        _row("s1", 0.0, 12.0, "SPEAKER_01"),  # >= 8s -> lấy 3 cửa sổ 0.2, 0.5, 0.8
        _row("s2", 13.0, 15.5, "SPEAKER_02"),  # 2.5s (>= 2.0s)
    ]

    def fake_embedding(start: float, end: float) -> list[float]:
        mid = (start + end) * 0.5
        if mid > 12.5:
            return [0.05, 0.95, 0.0, 0.0]  # gia linh
        if 4.5 <= mid <= 7.5:
            return [0.0, 0.0, 1.0, 0.0]  # cửa sổ giữa bị nhiễu / chuyển giọng
        return [0.96, 0.05, 0.0, 0.0]  # văn tài ở đầu và cuối đoạn

    matches, audit = identify_speakers_from_embeddings(rows, fake_embedding, candidates)
    assert matches["SPEAKER_01"].user_id == "u-tai"
    assert matches["SPEAKER_02"].user_id == "u-linh"
    assert audit["diagnostics"]["SPEAKER_01"]["status"] == "matched"
    assert audit["diagnostics"]["SPEAKER_02"]["status"] == "matched"
    assert "embedding" not in json.dumps(audit)


def test_splits_single_merged_live_segment_into_two_enrolled_employees() -> None:
    """Một đoạn 20s bị Gemini Live gộp cả 2 người (không có word timestamps) phải được tách và gán đúng cả 2 tên."""
    candidates = [
        VoiceprintCandidate(user_id="u-tai", display_name="văn tài", embedding=[1.0, 0.0, 0.0, 0.0]),
        VoiceprintCandidate(user_id="u-linh", display_name="gia linh", embedding=[0.0, 1.0, 0.0, 0.0]),
    ]
    merged_rows = [
        {
            "sourceId": "s1",
            "startTime": 0.0,
            "endTime": 20.0,
            "speakerLabel": "SPEAKER_01",
            "text": "Xin chào mọi người tôi là Văn Tài phụ trách kỹ thuật. Chào các bạn mình là Gia Linh phụ trách thiết kế.",
        }
    ]

    def fake_embedding(start: float, end: float) -> list[float]:
        mid = (start + end) * 0.5
        return [0.96, 0.04, 0.0, 0.0] if mid < 10.0 else [0.04, 0.96, 0.0, 0.0]

    split_rows, split_audit = split_long_turns_by_voiceprints_from_embeddings(
        merged_rows,
        fake_embedding,
        candidates,
    )
    assert split_audit["status"] == "split"
    assert split_audit["detectedSpeakers"] == 2
    assert len(split_rows) == 2
    assert split_rows[0]["speakerLabel"] == "SPEAKER_01"
    assert split_rows[1]["speakerLabel"] == "SPEAKER_02"
    assert "Văn Tài" in split_rows[0]["text"]
    assert "Gia Linh" in split_rows[1]["text"]

    # Chạy bước đối chiếu danh tính sau khi tách -> cả hai nhãn đều khớp đúng tên nhân viên
    matches, id_audit = identify_speakers_from_embeddings(split_rows, fake_embedding, candidates)
    assert id_audit["status"] == "completed"
    assert matches["SPEAKER_01"].display_name == "văn tài"
    assert matches["SPEAKER_02"].display_name == "gia linh"


def test_identifies_speaker_with_only_short_segments_via_fallback() -> None:
    """Speaker chỉ có các lượt nói ngắn (1.2s..1.9s) vẫn được nhận diện qua nhánh fallback."""
    candidates = [
        VoiceprintCandidate(user_id="u-an", display_name="Nguyễn An", embedding=[1.0, 0.0, 0.0, 0.0]),
        VoiceprintCandidate(user_id="u-binh", display_name="Trần Bình", embedding=[0.0, 1.0, 0.0, 0.0]),
    ]
    rows = [
        _row("s1", 0.0, 1.5, "SPEAKER_01"),
        _row("s2", 2.0, 3.4, "SPEAKER_01"),
    ]

    def fake_embedding(_start: float, _end: float) -> list[float]:
        return [0.95, 0.05, 0.0, 0.0]

    matches, audit = identify_speakers_from_embeddings(rows, fake_embedding, candidates)
    assert audit["status"] == "completed"
    assert matches["SPEAKER_01"].user_id == "u-an"
    assert matches["SPEAKER_01"].display_name == "Nguyễn An"
