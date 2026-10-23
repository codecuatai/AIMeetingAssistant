"""Contract checks for diarization without downloading model weights."""

from types import SimpleNamespace

import pytest

from core.config import WorkerSettings
from pipelines.speaker_diarization.alignment import majority_overlap_alignment
from pipelines.speaker_diarization.models import AlignedSegment, SpeakerTurn
from providers.diarization.factory import build_diarization_provider
from providers.diarization.pyannote import PyannoteDiarizationProvider


class _Store:
    def get(self, key: str) -> bytes:
        assert key == "meeting.wav"
        return b"RIFF-test-data"


class _Annotation:
    def itertracks(self, *, yield_label: bool):
        assert yield_label
        # Deliberately unsorted, with native labels in a different order.
        yield SimpleNamespace(start=5.0, end=8.0), None, "voice-B"
        yield SimpleNamespace(start=0.0, end=2.0), None, "voice-A"
        yield SimpleNamespace(start=8.0, end=9.0), None, "voice-A"


def test_pyannote_assigns_stable_labels_by_first_occurrence(monkeypatch) -> None:
    calls = []

    def fake_pipeline(audio: dict, **kwargs):
        assert audio == {"waveform": "decoded", "sample_rate": 16000}
        calls.append(kwargs)
        return SimpleNamespace(exclusive_speaker_diarization=_Annotation())

    monkeypatch.setattr(
        "providers.diarization.pyannote._load_pipeline", lambda *args: fake_pipeline
    )
    monkeypatch.setattr(
        "providers.diarization.pyannote._waveform_from_pcm16",
        lambda media: {"waveform": "decoded", "sample_rate": 16000},
    )
    provider = PyannoteDiarizationProvider(store=_Store(), model="fake", num_speakers=2)

    turns = provider.diarize("meeting.wav")

    assert [(turn.speaker_label, turn.start_time, turn.end_time) for turn in turns] == [
        ("SPEAKER_00", 0.0, 2.0),
        ("SPEAKER_01", 5.0, 8.0),
        ("SPEAKER_00", 8.0, 9.0),
    ]
    assert calls == [{"num_speakers": 2}]


def test_factory_selects_pyannote_and_rejects_unknown_provider() -> None:
    settings = WorkerSettings(diarization_provider="pyannote", diarization_num_speakers=2)
    assert isinstance(build_diarization_provider(settings, _Store()), PyannoteDiarizationProvider)
    with pytest.raises(ValueError, match="Unsupported diarization provider"):
        build_diarization_provider(WorkerSettings(diarization_provider="unknown"), _Store())


def test_alignment_aggregates_turns_and_marks_ambiguous_speech() -> None:
    segments = [AlignedSegment("s1", 0, 6, None), AlignedSegment("s2", 6, 10, None)]
    turns = [
        SpeakerTurn("SPEAKER_00", 0, 2),
        SpeakerTurn("SPEAKER_01", 2, 4),
        SpeakerTurn("SPEAKER_00", 4, 6),
        SpeakerTurn("SPEAKER_00", 6, 8),
        SpeakerTurn("SPEAKER_01", 8, 10),
    ]
    aligned = majority_overlap_alignment(segments, turns)
    assert [row.speaker_label for row in aligned] == ["SPEAKER_00", None]
