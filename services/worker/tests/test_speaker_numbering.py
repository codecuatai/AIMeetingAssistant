"""Kiểm thử chuẩn hóa nhãn người nói 1-based và fast-path sau khi thu trực tiếp."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.config import WorkerSettings
from infrastructure.state import MemoryPipelineStateStore
from infrastructure.storage import MemoryObjectStore
from pipelines.runner import PipelineRunner
from pipelines.speaker_diarization.numbering import normalize_one_based_speakers


def test_normalize_one_based_speakers_remaps_zero_based_preserving_unknown_and_custom():
    rows = [
        {"sourceId": "s1", "speakerLabel": "SPEAKER_UNKNOWN"},
        {"sourceId": "s2", "speakerLabel": "SPEAKER_00"},
        {"sourceId": "s3", "speakerLabel": "SPEAKER_02"},
        {"sourceId": "s4", "speakerLabel": "SPEAKER_00"},
        {"sourceId": "s5", "speakerLabel": "Chị Lan"},
    ]
    normalized = normalize_one_based_speakers(rows)
    assert [row["speakerLabel"] for row in normalized] == [
        "SPEAKER_UNKNOWN",
        "SPEAKER_01",
        "SPEAKER_02",
        "SPEAKER_01",
        "Chị Lan",
    ]


def test_realtime_diarize_reuses_live_speaker_labels_without_running_heavy_diarizer():
    runner = PipelineRunner.__new__(PipelineRunner)
    runner.settings = WorkerSettings(object_storage_backend="memory", state_backend="memory")
    runner.objects = MemoryObjectStore()
    runner.state = MemoryPipelineStateStore()
    saved = []
    runner.meetings = SimpleNamespace(replace_utterances=lambda mid, rows: saved.extend(rows))
    runner.diarizer = SimpleNamespace(
        diarize=lambda *args, **kwargs: pytest.fail("heavy diarizer must not run when live speakers are ready")
    )

    transcript = {
        "source": "realtime_preview",
        "segments": [
            {"sourceId": "s1", "startTime": 0.0, "endTime": 2.0, "text": "Xin chào", "speakerLabel": "SPEAKER_01"},
            {"sourceId": "s2", "startTime": 2.3, "endTime": 4.5, "text": "Chào bạn", "speakerLabel": "SPEAKER_02"},
        ],
    }
    aligned = runner._diarize("meeting", {"objectKey": "normalized.wav"}, transcript, 1)
    assert aligned["speakerCount"] == 2
    assert aligned["_ai"]["provider"] == "wespeaker_live"
    assert [row["speakerLabel"] for row in saved] == ["SPEAKER_01", "SPEAKER_02"]
