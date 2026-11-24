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
