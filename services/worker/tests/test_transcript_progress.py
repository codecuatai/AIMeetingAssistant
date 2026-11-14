import io
import json
from types import SimpleNamespace

import pytest

from ai_runtime import ApiQuotaError, resolve_profile
from infrastructure.state import MemoryPipelineStateStore
from infrastructure.storage import MemoryObjectStore
from pipelines.runner import PipelineRunner
from pipelines.speech_to_text.models import TranscriptSegment
from providers.asr.faster_whisper import FasterWhisperAsrProvider
from providers.asr.gemini import GeminiSpeechProvider
from providers.auto import AutoProvider


def sse(events):
    return io.BytesIO(b''.join(b'data: ' + json.dumps(event).encode() + b'\n\n' for event in events))


def test_gemini_preview_arrives_before_completion_and_preserves_words(monkeypatch):
    provider = GeminiSpeechProvider(store=MemoryObjectStore(), base_url="https://api.test", api_key="fake", model="test")
    seen = []
    provider._on_progress = seen.append
    # Force both previews through the throttle without sleeping.
    monkeypatch.setattr("providers.asr.gemini.time.monotonic", iter([1.0, 2.0, 3.0, 4.0]).__next__)
    annotation = {"type": "word_info", "text": "Xin chào", "speaker": "a", "start_offset": "0s", "end_offset": "1s"}

    def events():
        yield {"event_type": "step.start", "index": 0, "step": {"type": "thought"}}
        yield {"event_type": "step.delta", "index": 0, "delta": {"type": "text", "text": "private reasoning"}}
        yield {"event_type": "step.start", "index": 1, "step": {"type": "model_output"}}
        yield {"event_type": "step.delta", "index": 1, "delta": {"type": "text", "text": "Xin "}}
        assert seen == ["Xin"]  # Consumer ran before the rest of the response arrived.
        yield {"event_type": "step.delta", "index": 1, "delta": {"type": "text", "text": "chào"}}
        yield {"event_type": "step.delta", "index": 1, "delta": {"type": "text_annotation_delta", "annotations": [annotation]}}
        yield {"event_type": "interaction.completed", "interaction": {"status": "completed"}}

    lines = (b'data: ' + json.dumps(event).encode() + b'\n\n' for event in events())
    result = provider._stream_result(line for block in lines for line in block.splitlines(keepends=True))
    assert result["steps"][0]["content"][0] == {"text": "Xin chào", "annotations": [annotation]}
    assert "private" not in str(seen)


def test_disconnected_gemini_stream_is_not_accepted_as_final():
    provider = GeminiSpeechProvider(store=MemoryObjectStore(), base_url="https://api.test", api_key="fake", model="test")
    provider._on_progress = lambda text: None
    with pytest.raises(RuntimeError, match="disconnected"):
        provider._stream_result(sse([{"event_type": "step.start", "index": 0, "step": {"type": "model_output"}}]))


def test_faster_whisper_reports_progress_while_generator_is_still_running(monkeypatch):
    store = MemoryObjectStore()
    store.put("audio", b"fixture", content_type="audio/wav")
    provider = FasterWhisperAsrProvider(store=store)
    seen = []

    def segments():
        yield SimpleNamespace(start=0, end=2, text="Xin chào", words=[])
        assert seen == ["Xin chào"]
        yield SimpleNamespace(start=2, end=4, text="cuộc họp", words=[])

    monkeypatch.setattr(provider, "_get_model", lambda: SimpleNamespace(transcribe=lambda *a, **kw: (segments(), None)))
    result = provider.transcribe_with_progress("audio", on_progress=seen.append)
    assert seen == ["Xin chào", "Xin chào cuộc họp"]
    assert [row.source_id for row in result] == ["s1", "s2"]


def test_auto_replaces_partial_api_preview_when_falling_back():
    profile = resolve_profile({"AI_MODE": "auto", "GEMINI_API_KEY": "fake",
                               "ASR_API_PROVIDER": "gemini", "DIARIZATION_API_PROVIDER": "gemini"})
    seen = []

    def primary(*a, on_progress, **kw):
        on_progress("API partial")
        raise ApiQuotaError("quota")

    def local(*a, on_progress, **kw):
        on_progress("Local result")
        return [TranscriptSegment("s1", 0, 2, "Local result")]

    provider = AutoProvider(SimpleNamespace(transcribe_with_progress=primary), {
        "transcribe": lambda: SimpleNamespace(transcribe_with_progress=local),
    }, profile, profile.local_fallback)
    result = provider.transcribe_with_progress("audio", on_progress=seen.append)
    assert seen == ["API partial", "", "Local result"]
    assert result[0].text == "Local result"


def test_preview_is_durable_but_not_written_as_final_utterances():
    runner = PipelineRunner.__new__(PipelineRunner)
    runner.state = MemoryPipelineStateStore()
    saved = []
    runner.meetings = SimpleNamespace(replace_utterances=lambda mid, rows: saved.extend(rows))
    runner.events = SimpleNamespace(publish=lambda *args: None)

    def transcribe(*a, on_progress, **kw):
        on_progress("Xin chào")
        assert runner.state.get("meeting", 3, "ASR_PREVIEW").output["text"] == "Xin chào"
        assert saved == []
        return [TranscriptSegment("s1", 0, 2, "Xin chào")]

    runner.asr = SimpleNamespace(transcribe_with_progress=transcribe)
    runner._transcribe("meeting", {"objectKey": "audio"}, 3)
    assert runner.state.get("meeting", 3, "ASR_PREVIEW").output["isFinal"]
    assert saved[0]["text"] == "Xin chào"
    assert runner.state.get("meeting", 1, "ASR_PREVIEW") is None


def test_realtime_pipeline_reuses_preview_instead_of_running_full_asr():
    runner = PipelineRunner.__new__(PipelineRunner)
    runner.state = MemoryPipelineStateStore()
    saved = []
    runner.meetings = SimpleNamespace(
        meeting=lambda mid: {"meetingId": mid, "operationalMode": "REALTIME_STREAMING"},
        replace_utterances=lambda mid, rows: saved.extend(rows),
    )
    runner.state.complete("meeting", 3, "ASR_PREVIEW", {
        "protocolVersion": 2,
        "isFinal": True,
        "coverageComplete": True,
        "source": "recording",
        "text": "Xin chào realtime",
        "endSeconds": 8.0,
        "segments": [{
            "sourceId": "s1",
            "startTime": 0.4,
            "endTime": 1.8,
            "text": "Xin chào realtime",
            "speakerLabel": "SPEAKER_UNKNOWN",
            "isFinal": True,
        }],
    })
    runner.asr = SimpleNamespace(transcribe=lambda *args, **kwargs: pytest.fail("full ASR must not run"))

    result = runner._transcribe("meeting", {"objectKey": "normalized.wav"}, 3)

    assert result["source"] == "realtime_preview"
    assert result["count"] == 1
    assert saved[0]["text"] == "Xin chào realtime"
    from pipelines.speaker_diarization.models import SpeakerTurn
    runner.diarizer = SimpleNamespace(diarize=lambda *args: [SpeakerTurn(speaker_label="SPEAKER_01", start_time=0, end_time=8)])
    runner._auto_merge_speakers = lambda *args: {}
    aligned = runner._diarize("meeting", {"objectKey": "normalized.wav"}, result, 3)
    assert aligned["segments"][0]["sourceId"] == "s1"
    assert aligned["segments"][0]["text"] == "Xin chào realtime"
    assert aligned["segments"][0]["speakerLabel"] == "SPEAKER_01"


@pytest.mark.parametrize("snapshot", [
    {"source": "recording", "text": "legacy preview"},
    {"source": "recording", "protocolVersion": 2, "isFinal": False, "coverageComplete": False},
    {"source": "recording", "protocolVersion": 2, "isFinal": True, "coverageComplete": False},
    {"source": "recording", "protocolVersion": 2, "isFinal": True, "coverageComplete": True,
     "segments": [{"text": "pending", "isFinal": False}]},
])
def test_incomplete_or_legacy_preview_cannot_skip_batch_asr(snapshot):
    runner = PipelineRunner.__new__(PipelineRunner)
    runner.state = MemoryPipelineStateStore()
    calls = []
    saved = []
    runner.meetings = SimpleNamespace(
        meeting=lambda mid: {"operationalMode": "REALTIME_STREAMING"},
        replace_utterances=lambda mid, rows: saved.extend(rows),
    )
    runner.state.complete("meeting", 1, "ASR_PREVIEW", snapshot)
    runner.events = SimpleNamespace(publish=lambda *args: None)

    def transcribe(*args):
        calls.append(args)
        return [TranscriptSegment("s1", 0, 1, "Complete recording")]

    runner.asr = SimpleNamespace(transcribe=transcribe)
    result = runner._transcribe("meeting", {"objectKey": "normalized.wav"})
    assert len(calls) == 1
    assert result["segments"][0]["text"] == "Complete recording"


def test_realtime_preview_skips_gemini_batch_diarizer_and_uses_local_turns(tmp_path):
    from core.config import WorkerSettings
    from providers.asr.gemini import GeminiSpeechProvider
    import io
    import wave

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x00\x10" * 16000)
    store = MemoryObjectStore()
    store.put("normalized.wav", buf.getvalue(), content_type="audio/wav")

    runner = PipelineRunner.__new__(PipelineRunner)
    runner.settings = WorkerSettings(
        object_storage_backend="memory",
        state_backend="memory",
        diarization_model_dir=str(tmp_path),
    )
    runner.objects = store
    runner.state = MemoryPipelineStateStore()
    saved = []
    runner.meetings = SimpleNamespace(replace_utterances=lambda mid, rows: saved.extend(rows))
    gemini = GeminiSpeechProvider(store=store, base_url="https://api.test", api_key="fake", model="test")
    gemini.diarize = lambda *args, **kwargs: pytest.fail("Gemini batch diarize must not run on realtime preview")
    runner.asr = gemini
    runner.diarizer = gemini

    transcript = {
        "source": "realtime_preview",
        "segments": [{"sourceId": "s1", "startTime": 0.1, "endTime": 0.8, "text": "Xin chào"}],
    }
    aligned = runner._diarize("meeting", {"objectKey": "normalized.wav"}, transcript, 1)
    assert aligned["_ai"]["executionMode"] == "local"
    assert aligned["_ai"]["provider"] in {"energy", "pyannote"}
    assert len(saved) == 1
