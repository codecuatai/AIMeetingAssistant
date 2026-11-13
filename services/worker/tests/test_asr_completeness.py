"""Regression cases for missing text, timestamp resets and resumable file ASR."""

import io
import json
import wave
from types import SimpleNamespace

import pytest

from infrastructure.state import MemoryPipelineStateStore
from infrastructure.storage import MemoryObjectStore
from pipelines.runner import PipelineRunner
from providers.asr.gemini import GeminiSpeechProvider
from providers.asr.gemini_transcript import (
    IncompleteTranscriptionError, coverage_issues, parse_response, speaker_labels,
)


def wav(duration, active=False):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(100)
        writer.writeframes((b"\x10\x27" if active else b"\0\0") * int(duration * 100))
    return buffer.getvalue()


def response(*words, text=None):
    return {"status": "completed", "steps": [{"type": "model_output", "content": [
        {"type": "text", "text": text or " ".join(w["text"] for w in words), "annotations": list(words)}
    ]}]}


def word(text, start, end, speaker="a"):
    return {"type": "word_info", "text": text, "start_offset": f"{start}s",
            "end_offset": f"{end}s", "speaker": speaker}


def provider(store, **kw):
    return GeminiSpeechProvider(store=store, base_url="https://test.invalid", api_key="test", model="test", **kw)


def test_text_without_annotations_cannot_be_silently_lost():
    words, issues, text = parse_response(response(word("môi trường", 0, 1), text="môi trường developer team"), 3)
    assert text == "môi trường developer team"
    assert issues == ["text_annotation_mismatch"]
    assert len(words) == 1


def test_invalid_word_is_audited_even_when_other_words_are_valid():
    _, issues, text = parse_response(response(word("Scrum", "bad", 1), word("Master", 1, 2)), 3)
    assert issues == ["invalid_annotation_timing"]
    assert text == "Scrum Master"


def test_utf8_byte_indices_recover_missing_annotation_text():
    item = word("", 0, 1)
    item.update(start_index=0, end_index=len("Tiếng".encode()))
    words, issues, _ = parse_response(response(item, text="Tiếng"), 2)
    assert not issues
    assert words[0]["text"] == "Tiếng"


def test_video11_timestamp_reset_is_not_accepted_as_completed():
    _, issues, _ = parse_response(response(word("nên", 887.7, 887.8), word("Cái", 13, 13.2)), 1357)
    assert "timestamp_reset" in issues


def test_missing_speaker_keeps_text_without_inventing_an_identity():
    words, issues, _ = parse_response(response(word("Xin chào", 0, 1, speaker=None)), 2)
    labels, count = speaker_labels(words, [], 0)
    assert not issues
    assert labels == {"": "SPEAKER_UNKNOWN"}
    assert count == 0


def test_speaker_references_remap_provider_local_labels():
    words = [{"speaker": "local-b", "start_time": 0, "end_time": 2},
             {"speaker": "local-a", "start_time": 3, "end_time": 5}]
    labels, count = speaker_labels(words, [{"speaker": "SPEAKER_00", "start": 0, "end": 2},
                                          {"speaker": "SPEAKER_01", "start": 3, "end": 5}], 2)
    assert labels == {"local-b": "SPEAKER_00", "local-a": "SPEAKER_01"}
    assert count == 2


def test_silence_tail_is_valid_but_uncovered_active_audio_is_suspicious():
    words = [{"start_time": 0, "end_time": 2}]
    assert coverage_issues(wav(20), words, 0, 20) == []
    assert coverage_issues(wav(20, active=True), words, 0, 20) == ["uncovered_active_audio"]
    assert coverage_issues(wav(3, active=True), [], 0, 3) == ["uncovered_active_audio"]
    # Tail outro music/silence with is_tail=True should not be flagged as missing speech
    assert coverage_issues(wav(20, active=True), words, 0, 20, is_tail=True) == []
    assert coverage_issues(wav(3, active=True), [], 0, 3, is_tail=True) == []


def test_bad_chunk_keeps_raw_response_and_has_no_success_cache(monkeypatch):
    store = MemoryObjectStore()
    store.put("a.wav", wav(10), content_type="audio/wav")
    asr = provider(store)
    monkeypatch.setattr(asr, "_recognize", lambda a: response(word("missing", "bad", 1), word("valid", 1, 2)))
    with pytest.raises(IncompleteTranscriptionError):
        asr.transcribe("a.wav")
    assert any("responses/" in k for k in store.objects)
    assert not any(k.endswith("complete.json") for k in store.objects)


def test_chunk_retry_uses_saved_results_and_publishes_global_time(monkeypatch):
    store = MemoryObjectStore()
    store.put("a.wav", wav(61), content_type="audio/wav")
    asr = provider(store, chunk_seconds=30)
    calls = []

    def recognize(audio):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("network")
        # Short words do not seed a voice prefix in this boundary fixture.
        return response(word("câu", 2, 2.5))

    monkeypatch.setattr(asr, "_recognize", recognize)
    with pytest.raises(RuntimeError):
        asr.transcribe("a.wav")
    assert len(asr.partial_segments) == 1
    rows = asr.transcribe("a.wav")
    assert len(calls) == 4  # Retry reuses chunk one; only two remaining requests.
    assert [r.start_time for r in rows] == [2, 30, 60]
    assert [r.text for r in rows] == ["câu"] * 3
    assert asr.quality["processedSeconds"] == 61
    asr.diarize("a.wav")
    assert len(calls) == 4
    # Independent short utterances have no acoustic reference linking their
    # labels. Preserve their words without claiming three different people.
    assert {turn.speaker_label for turn in asr.diarize("a.wav")} == {"SPEAKER_UNKNOWN"}


def test_failed_asr_keeps_partial_text_and_never_finalizes_preview():
    runner = PipelineRunner.__new__(PipelineRunner)
    runner.state = MemoryPipelineStateStore()
    saved = []
    runner.meetings = SimpleNamespace(replace_utterances=lambda m, rows: saved.extend(rows))
    runner.events = SimpleNamespace(publish=lambda *args: None)

    def transcribe(*args, on_progress, **kwargs):
        on_progress("đã nhận được")
        raise IncompleteTranscriptionError("timestamp_reset")

    runner.asr = SimpleNamespace(transcribe_with_progress=transcribe,
        partial_segments=[{"start": 0, "end": 2, "text": "đã nhận được"}])
    with pytest.raises(IncompleteTranscriptionError):
        runner._transcribe("meeting", {"objectKey": "a.wav"})
    assert saved[0]["text"] == "đã nhận được"
    assert runner.state.get("meeting", 1, "ASR_PREVIEW").output["isFinal"] is False


def test_legacy_cache_is_not_reused(monkeypatch):
    import hashlib

    store = MemoryObjectStore()
    audio = wav(3)
    store.put("a.wav", audio, content_type="audio/wav")
    legacy = "a.wav.gemini-" + hashlib.sha256(audio + b"test").hexdigest() + ".json"
    store.put(legacy, json.dumps({"segments": [], "turns": []}).encode(), content_type="application/json")
    asr = provider(store)
    calls = []
    monkeypatch.setattr(asr, "_recognize", lambda a: (calls.append(1) or response(word("đủ", 0, 1))))
    assert asr.transcribe("a.wav")[0].text == "đủ"
    assert len(calls) == 1


def test_bad_timing_is_repaired_with_bounded_smaller_requests(monkeypatch):
    store = MemoryObjectStore()
    store.put("a.wav", wav(60), content_type="audio/wav")
    asr = provider(store)
    calls = []

    def recognize(audio):
        calls.append(1)
        if len(calls) == 1:
            return response(word("bad", 50, 51), word("reset", 2, 3))
        return response(word("đủ", 2, 2.5))

    monkeypatch.setattr(asr, "_recognize", recognize)
    rows = asr.transcribe("a.wav")
    # Both child windows contain identical silence in this fixture, so their
    # content-addressed raw response is shared as well.
    assert len(calls) == 2
    assert [r.start_time for r in rows] == [2, 30]
    assert asr.quality["repairCount"] == 1
    assert asr.quality["chunkCount"] == 2


def test_context_boundary_word_and_speaker_reference_are_not_duplicated(monkeypatch):
    store = MemoryObjectStore()
    store.put("a.wav", wav(31), content_type="audio/wav")
    asr = provider(store, chunk_seconds=30)
    calls = []

    def recognize(audio):
        calls.append(1)
        if len(calls) == 1:
            return response(word("intro", 2, 6), word("boundary", 29.7, 30.4))
        # Four-second acoustic reference + 0.5s silence + body from second 28.
        return response(word("intro", 0, 4, "renamed"), word("boundary", 6.2, 6.9, "renamed"))

    monkeypatch.setattr(asr, "_recognize", recognize)
    rows = asr.transcribe("a.wav")
    assert [r.text for r in rows] == ["intro", "boundary"]
    assert rows[-1].start_time == pytest.approx(29.7)
    assert [turn.speaker_label for turn in asr.diarize("a.wav")] == ["SPEAKER_00", "SPEAKER_00"]
    assert len(calls) == 2


@pytest.mark.parametrize("has_acknowledgement", [True, False])
def test_short_closing_speech_is_checked_without_forcing_music_into_text(monkeypatch, has_acknowledgement):
    store = MemoryObjectStore()
    store.put("a.wav", wav(20, active=True), content_type="audio/wav")
    asr = provider(store)
    calls = []

    def recognize(audio):
        calls.append(1)
        if len(calls) == 1:
            return response(word("context", 0, 11))
        return response(word("Ok", 8, 8.2)) if has_acknowledgement else response()

    monkeypatch.setattr(asr, "_recognize", recognize)
    rows = asr.transcribe("a.wav")
    assert len(calls) == 2
    assert [r.text for r in rows] == (["context", "Ok"] if has_acknowledgement else ["context"])
    if has_acknowledgement:
        assert rows[-1].start_time == 16
    assert asr.quality["tailVerification"] == {"checked": True, "newWords": int(has_acknowledgement)}


def test_new_validation_policy_rechecks_outputs_without_repeating_recognition(monkeypatch):
    store = MemoryObjectStore()
    store.put("a.wav", wav(3), content_type="audio/wav")
    asr = provider(store)
    monkeypatch.setattr(asr, "_recognize", lambda a: response(word("đủ", 0, 1)))
    asr.transcribe("a.wav")
    key = next(k for k in store.objects if k.endswith("complete.json"))
    old = json.loads(store.get(key))
    old["quality"]["validationVersion"] = 1
    store.put(key, json.dumps(old).encode(), content_type="application/json")
    monkeypatch.setattr(asr, "_recognize", lambda a: pytest.fail("must reuse raw response"))
    assert asr.transcribe("a.wav")[0].text == "đủ"
    assert asr.quality["validationVersion"] == asr.validation_version
