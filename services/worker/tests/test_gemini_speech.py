"""Kiểm tra Gemini chia sẻ kết quả ASR/diarization và timestamp thực tế."""

import io
import wave

from infrastructure.storage import MemoryObjectStore
from providers.asr.gemini import GeminiSpeechProvider


def test_gemini_uses_one_recognition_for_transcript_and_speakers(monkeypatch):
    audio = io.BytesIO()
    with wave.open(audio, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(16000)
        writer.writeframes(b"\0\0" * 16000)
    store = MemoryObjectStore()
    store.put("meeting.wav", audio.getvalue(), content_type="audio/wav")
    provider = GeminiSpeechProvider(
        store=store, base_url="https://generativelanguage.googleapis.com",
        api_key="test-key", model="gemini-3.5-transcribe",
    )
    calls = []

    def recognize(_audio):
        calls.append(1)
        return {"steps": [{"content": [{"annotations": [
            {"type": "word_info", "text": "bad", "speaker": "spk:0",
             "start_offset": "not-a-timestamp", "end_offset": "0.050s"},
            {"type": "word_info", "text": "Hello", "speaker": "spk:0",
             "start_offset": "0.100s", "end_offset": "0.300s"},
            {"type": "word_info", "text": "I", "speaker": "spk:1",
             "start_offset": "0.500s", "end_offset": "0.500s"},
        ]}]}]}

    monkeypatch.setattr(provider, "_recognize", recognize)
    transcript = provider.transcribe("meeting.wav")
    speakers = provider.diarize("meeting.wav")
    assert len(calls) == 1
    assert [turn.speaker_label for turn in speakers] == ["SPEAKER_00", "SPEAKER_01"]
    assert [part.text for part in transcript] == ["Hello", "I"]
    assert transcript[1].words[0].end_time > transcript[1].words[0].start_time
