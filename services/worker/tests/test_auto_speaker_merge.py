"""Tự gộp khi model độc lập xác nhận; giữ giọng mới, giọng chồng và manual override."""

import io
from types import SimpleNamespace
import wave

import pytest

from infrastructure.state import MemoryPipelineStateStore
from infrastructure.storage import MemoryObjectStore
from pipelines.runner import PipelineRunner
from pipelines.speaker_diarization.auto_merge import build_verification_audio, verified_short_speaker_merges
from pipelines.speaker_diarization.models import SpeakerTurn as Turn
from providers.diarization.nemotron import NemotronDiarizationProvider


PRIMARY = [Turn("A", 0, 8), Turn("B", 10, 18), Turn("C", 20, 20.8)]


def wav():
    output = io.BytesIO()
    with wave.open(output, "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(16000)
        target.writeframes(b"\0\0" * (25 * 16000))
    return output.getvalue()


def test_short_fragment_merges_into_same_acoustic_voice_without_manual_mapping():
    reference = [Turn("voice1", 0, 8), Turn("voice2", 10, 18), Turn("voice2", 20, 20.8)]
    assert verified_short_speaker_merges(PRIMARY, reference)["aliases"] == {"C": "B"}


@pytest.mark.parametrize("reference", [
    [Turn("voice1", 0, 8), Turn("voice2", 10, 18), Turn("new-voice", 20, 20.8)],
    [Turn("voice1", 0, 8), Turn("voice2", 10, 18), Turn("voice2", 20, 20.8), Turn("voice1", 20, 20.7)],
    [Turn("same", 0, 8), Turn("same", 10, 18), Turn("same", 20, 20.8)],
    [],
])
def test_no_merge_for_real_third_voice_overlapping_reference_or_ambiguous_anchor(reference):
    assert verified_short_speaker_merges(PRIMARY, reference)["aliases"] == {}


def test_simultaneous_primary_voices_are_never_merged():
    primary = [Turn("A", 0, 8), Turn("C", 3, 4)]
    assert verified_short_speaker_merges(primary, [Turn("same", 0, 8)])["aliases"] == {}


def test_verification_is_bounded_and_does_not_change_source_turn_timestamps():
    primary = [Turn("A", 0, 8), Turn("B", 10, 18), Turn("C", 20, 20.8)]
    montage, manifest = build_verification_audio(wav(), primary)
    with wave.open(io.BytesIO(montage), "rb") as source:
        assert source.getnframes() / source.getframerate() < 60
    assert sum(round(turn.end_time-turn.start_time, 3) for turn in manifest if turn.speaker_label == "A") == 8
    assert primary == PRIMARY
    with pytest.raises(ValueError, match="outside audio"):
        build_verification_audio(wav(), [Turn("A", 0, 8), Turn("C", 50, 51)])


def runner():
    instance = object.__new__(PipelineRunner)
    instance.settings = SimpleNamespace(ai_mode="auto", auto_merge_speakers=True, local_fallback=SimpleNamespace(
        diarization_provider="nemotron", diarization_base_url="http://local.test", diarization_api_key="test"))
    instance.state = MemoryPipelineStateStore()
    instance.objects = MemoryObjectStore()
    instance.objects.put("audio.wav", wav(), content_type="audio/wav")
    instance.diarizer = SimpleNamespace()
    return instance


def test_reference_is_cached_and_automatic_result_is_audited(monkeypatch):
    instance = runner()
    _, manifest = build_verification_audio(wav(), PRIMARY)
    reference = [Turn("voice1" if row.speaker_label == "A" else "voice2", row.start_time, row.end_time) for row in manifest]
    calls = []

    def diarize(self, key):
        calls.append(key)
        return reference

    monkeypatch.setattr(NemotronDiarizationProvider, "diarize", diarize)
    assert instance._auto_merge_speakers("meeting", 1, "audio.wav", PRIMARY) == {"C": "B"}
    assert instance._auto_merge_speakers("meeting", 1, "audio.wav", PRIMARY) == {"C": "B"}
    assert len(calls) == 1
    assert instance.state.get("meeting", 1, "SPEAKER_AUTO_MERGE").output["status"] == "applied"
    instance.state.complete("meeting", 1, "SPEAKER_CORRECTIONS", {"aliases": {"C": "A"}})
    rows = [{"sourceId": "s1", "text": "hello", "startTime": 20, "endTime": 20.8, "speakerLabel": "C"}]
    assert instance._correct_speakers("meeting", 1, rows, {"C": "B"}) == [{**rows[0], "speakerLabel": "A"}]


def test_unavailable_reference_does_not_fail_transcription(monkeypatch):
    instance = runner()

    def unavailable(*args, **kwargs):
        raise TimeoutError("local verification timed out")

    monkeypatch.setattr(NemotronDiarizationProvider, "diarize", unavailable)
    assert instance._auto_merge_speakers("meeting", 1, "audio.wav", PRIMARY) == {}
    assert instance.state.get("meeting", 1, "SPEAKER_AUTO_MERGE").output["status"] == "unavailable"


@pytest.mark.parametrize("mode,enabled,already_local", [("api_key", True, False), ("auto", False, False), ("auto", True, True)])
def test_api_only_disabled_and_existing_local_diarization_do_not_call_reference(monkeypatch, mode, enabled, already_local):
    instance = runner()
    instance.settings.ai_mode = mode
    instance.settings.auto_merge_speakers = enabled
    if already_local:
        instance.diarizer = SimpleNamespace(metadata=lambda component: {"executionMode": "local"})

    def forbidden(*args, **kwargs):
        pytest.fail("No reference call expected")

    monkeypatch.setattr(NemotronDiarizationProvider, "diarize", forbidden)
    assert instance._auto_merge_speakers("meeting", 1, "audio.wav", PRIMARY) == {}
