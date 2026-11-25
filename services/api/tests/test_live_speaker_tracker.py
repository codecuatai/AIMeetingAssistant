"""Kiểm thử nhận diện và đánh số người nói 1-based theo thời gian thực."""

from __future__ import annotations

import math

import pytest

from modules.realtime.speaker_tracker import EnrolledProfile, OnlineSpeakerTracker


def _voice_pcm(samples: int = 24000) -> bytes:
    return b"\x00\x04" * samples


def _basis(index: int, dim: int = 8) -> list[float]:
    vec = [0.0] * dim
    vec[index % dim] = 1.0
    return vec


@pytest.mark.asyncio
async def test_single_mic_assigns_speaker_01_then_speaker_02_and_matches_returning():
    vectors = {
        (0.0, 2.0): _basis(0),
        (2.5, 4.5): _basis(1),
        (5.0, 7.0): _basis(0),
    }

    async def fake_embed(pcm: bytes, sr: int) -> list[float] | None:
        # Khớp theo độ dài giả lập hoặc giá trị gắn qua slice_fn
        idx = int.from_bytes(pcm[:2], "little", signed=False)
        return vectors[(idx / 10.0, idx / 10.0 + 2.0)] if idx in (0, 25, 50) else _basis(0)

    def slice_fn(start: float, end: float) -> bytes | None:
        tag = round(start * 10)
        return tag.to_bytes(2, "little") + _voice_pcm(2000)

    tracker = OnlineSpeakerTracker(embedder=fake_embed)
    d1 = await tracker.classify_final("s1", 0.0, 2.0, slice_fn)
    d2 = await tracker.classify_final("s2", 2.5, 4.5, slice_fn)
    d3 = await tracker.classify_final("s3", 5.0, 7.0, slice_fn)

    assert d1 is not None and d1.speaker_label == "SPEAKER_01"
    assert d2 is not None and d2.speaker_label == "SPEAKER_02"
    assert d3 is not None and d3.speaker_label == "SPEAKER_01"


@pytest.mark.asyncio
async def test_partial_classification_runs_on_sliding_window_and_marks_provisional():
    async def fake_embed(pcm: bytes, sr: int) -> list[float] | None:
        return _basis(0)

    tracker = OnlineSpeakerTracker(embedder=fake_embed)
    assert not tracker.should_classify_partial("s1", 0.0, 0.5)
    assert tracker.should_classify_partial("s1", 0.0, 1.0)
    decision = await tracker.classify_partial("s1", 0.0, 1.0, lambda s, e: _voice_pcm(16000))
    assert decision is not None
    assert decision.speaker_label == "SPEAKER_01"
    assert decision.provisional is True
    # Không lặp lại trong cùng bucket < 2.5s
    assert not tracker.should_classify_partial("s1", 0.0, 1.8)
    # Chạy lại ở bucket >= 2.5s
    assert tracker.should_classify_partial("s1", 0.0, 2.6)


@pytest.mark.asyncio
async def test_short_utterance_inherits_context_and_supports_retroactive_correction():
    async def fake_embed(pcm: bytes, sr: int) -> list[float] | None:
        tag = pcm[0]
        return _basis(0) if tag == 1 else _basis(1)

    def slice_fn(start: float, end: float) -> bytes | None:
        marker = b"\x01" if start < 3.0 else b"\x02"
        return marker + _voice_pcm(16000)

    tracker = OnlineSpeakerTracker(embedder=fake_embed)
    first = await tracker.classify_final("s1", 0.0, 2.0, slice_fn)
    assert first is not None and first.speaker_label == "SPEAKER_01"

    # Câu ngắn 0.7s sát câu trước (<1.2s gap) kế thừa SPEAKER_01 nhưng cho phép hồi tố.
    short = await tracker.classify_final("s2", 2.4, 3.1, slice_fn)
    assert short is not None and short.speaker_label == "SPEAKER_01"

    # Ngay sau đó (gap 0.3s) là giọng SPEAKER_02 -> cập nhật hồi tố câu ngắn s2.
    third = await tracker.classify_final("s3", 3.4, 5.2, slice_fn)
    assert third is not None and third.speaker_label == "SPEAKER_02"
    assert third.retroactive_source_id == "s2"
    assert third.retroactive_label == "SPEAKER_02"


@pytest.mark.asyncio
async def test_dual_channel_separates_local_mic_and_remote_starting_at_speaker_01():
    async def fake_embed(pcm: bytes, sr: int) -> list[float] | None:
        # Hai người khác nhau bên remote tab audio
        return _basis(2) if pcm[0] == 2 else _basis(3)

    tracker = OnlineSpeakerTracker(embedder=fake_embed)
    # Nếu tab/video remote nói trước (mic im lặng), người đầu tiên phải là SPEAKER_01 (không nhảy cóc sang 02)
    tracker.record_channel_activity(0, 32000, mic_rms=0.001, remote_rms=0.08)
    tracker.record_channel_activity(32000, 48000, mic_rms=0.09, remote_rms=0.001)
    tracker.record_channel_activity(48000, 96000, mic_rms=0.001, remote_rms=0.08)

    r1 = await tracker.classify_final("s1", 0.0, 2.0, lambda s, e: b"\x02" + _voice_pcm(16000))
    m1 = await tracker.classify_final("s2", 2.1, 2.5, lambda s, e: _voice_pcm(4000))
    r2 = await tracker.classify_final("s3", 3.1, 5.2, lambda s, e: b"\x03" + _voice_pcm(16000))

    assert r1 is not None and r1.speaker_label == "SPEAKER_01"
    assert m1 is not None and m1.speaker_label == "SPEAKER_02"
    assert r2 is not None and r2.speaker_label == "SPEAKER_03"
    assert not math.isnan(tracker.last_final_end)

    # Nếu mic cục bộ nói trước thì mic là SPEAKER_01, người remote tách sang SPEAKER_02/SPEAKER_03
    tracker_mic_first = OnlineSpeakerTracker(embedder=fake_embed)
    tracker_mic_first.record_channel_activity(0, 16000, mic_rms=0.09, remote_rms=0.001)
    tracker_mic_first.record_channel_activity(16000, 48000, mic_rms=0.001, remote_rms=0.08)
    first_mic = await tracker_mic_first.classify_final("m1", 0.0, 1.0, lambda s, e: _voice_pcm(8000))
    first_rem = await tracker_mic_first.classify_final("r1", 1.1, 3.0, lambda s, e: b"\x02" + _voice_pcm(16000))
    assert first_mic is not None and first_mic.speaker_label == "SPEAKER_01"
    assert first_rem is not None and first_rem.speaker_label == "SPEAKER_02"


@pytest.mark.asyncio
async def test_partial_spike_does_not_pollute_final_speaker_profiles():
    async def fake_embed(pcm: bytes, sr: int) -> list[float] | None:
        # Partial đầu câu có giọng lạ thoáng qua (basis 1), nhưng câu chốt vẫn là người 1 (basis 0).
        if pcm[:1] == b"P":
            return _basis(1)
        return _basis(0)

    tracker = OnlineSpeakerTracker(embedder=fake_embed)
    await tracker.classify_final("s1", 0.0, 2.0, lambda s, e: b"F" + _voice_pcm(16000))
    p = await tracker.classify_partial("s2", 2.5, 4.2, lambda s, e: b"P" + _voice_pcm(16000))
    assert p is not None and p.speaker_label == "SPEAKER_02" and p.provisional is True
    # Không được lưu SPEAKER_02 tạm vào profiles trước khi final xác nhận
    assert [prof.label for prof in tracker.profiles] == ["SPEAKER_01"]

    # Ngay cả khi câu s2 lúc chốt hơi lệch (cos ~ 0.35), vẫn bám đúng SPEAKER_01
    async def borderline_embed(pcm: bytes, sr: int) -> list[float] | None:
        return [0.35, math.sqrt(1.0 - 0.35 * 0.35), 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]

    tracker.embedder = borderline_embed
    f2 = await tracker.classify_final("s2", 2.5, 5.0, lambda s, e: b"F" + _voice_pcm(16000))
    assert f2 is not None and f2.speaker_label == "SPEAKER_01"
    assert [prof.label for prof in tracker.profiles] == ["SPEAKER_01"]


@pytest.mark.asyncio
async def test_enrolled_profiles_identify_employees_and_keep_unknown_anonymous():
    enrolled = [
        EnrolledProfile(profile_id="vp-an", display_name="Nguyễn Văn An", centroid=_basis(0)),
        EnrolledProfile(profile_id="vp-binh", display_name="Trần Thị Bình", centroid=_basis(1)),
    ]

    async def fake_embed(pcm: bytes, sr: int) -> list[float] | None:
        tag = pcm[0]
        if tag == 1:
            return _basis(0)  # Khớp An
        if tag == 2:
            return _basis(2)  # Người lạ chưa đăng ký
        if tag == 3:
            # Mơ hồ giữa An và Bình (margin < 0.08) -> không được gán nhầm
            return [0.71, 0.70, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        return _basis(1)  # Khớp Bình

    tracker = OnlineSpeakerTracker(embedder=fake_embed, enrolled_profiles=enrolled)
    d1 = await tracker.classify_final("s1", 0.0, 2.0, lambda s, e: b"\x01" + _voice_pcm(16000))
    d2 = await tracker.classify_final("s2", 2.5, 4.5, lambda s, e: b"\x02" + _voice_pcm(16000))
    d3 = await tracker.classify_final("s3", 5.0, 7.0, lambda s, e: b"\x04" + _voice_pcm(16000))
    d4 = await tracker.classify_final("s4", 7.5, 9.5, lambda s, e: b"\x03" + _voice_pcm(16000))

    assert d1 is not None and d1.display_name == "Nguyễn Văn An" and d1.voice_profile_id == "vp-an"
    assert d1.identity_source == "AUTO_VOICE_MATCH"
    assert d2 is not None and d2.display_name is None and d2.speaker_label == "SPEAKER_02"
    assert d3 is not None and d3.display_name == "Trần Thị Bình" and d3.voice_profile_id == "vp-binh"
    assert d4 is not None and d4.display_name is None

