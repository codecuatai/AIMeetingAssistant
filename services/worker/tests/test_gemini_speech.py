"""Kiểm tra Gemini chia sẻ kết quả ASR/diarization và timestamp thực tế."""

import io
import json
import wave
import pytest
from ai_runtime import ApiQuotaError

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


def test_quota_tries_remaining_keys_and_retracts_failed_chunk_preview(monkeypatch):
    provider = GeminiSpeechProvider(store=MemoryObjectStore(), base_url="https://api.test",
                                   api_key="first", api_keys=("first", "second", "third"), model="test")
    calls, previews = [], []
    provider._prefix_text = "completed chunk"
    provider._on_progress = previews.append

    def recognize(audio, key):
        calls.append(key)
        assert audio == b"same audio"
        if key != "third":
            raise ApiQuotaError("quota")
        return {"status": "completed"}

    monkeypatch.setattr(provider, "_recognize_with_key", recognize)
    assert provider._recognize(b"same audio") == {"status": "completed"}
    assert calls == ["first", "second", "third"]
    assert previews == ["completed chunk", "completed chunk"]


@pytest.mark.parametrize("quota", [True, False])
def test_key_retry_is_bounded_and_does_not_mask_other_errors(monkeypatch, quota):
    provider = GeminiSpeechProvider(store=MemoryObjectStore(), base_url="https://api.test",
                                   api_key="first", api_keys=("first", "second"), model="test")
    calls = []

    def recognize(audio, key):
        calls.append(key)
        raise ApiQuotaError("quota") if quota else RuntimeError("non-quota failure")

    monkeypatch.setattr(provider, "_recognize_with_key", recognize)
    with pytest.raises(ApiQuotaError if quota else RuntimeError):
        provider._recognize(b"audio")
    assert len(calls) == (2 if quota else 1)


def test_file_transcription_keeps_one_key_for_entire_attempt(monkeypatch):
    provider = GeminiSpeechProvider(store=MemoryObjectStore(), base_url="https://api.test",
                                   api_key="test-key", model="test")
    calls = []

    def response(data, headers=None):
        result = io.BytesIO(json.dumps(data).encode())
        result.headers = headers or {}
        return result

    def open_request(req):
        calls.append(req)
        if req.full_url.endswith('/upload/v1beta/files'):
            assert req.get_header('X-goog-api-key') == 'selected-key'
            return response({}, {'X-Goog-Upload-URL': 'https://api.test/upload-data'})
        if req.full_url.endswith('/upload-data'):
            return response({'file': {'uri': 'https://api.test/files/audio'}})
        assert req.get_header('X-goog-api-key') == 'selected-key'
        payload = json.loads(req.data)
        assert payload['generation_config']['transcription_config']['mode']['timestamp_granularities'] == ['word']
        return response({'status': 'completed', 'steps': []})

    monkeypatch.setattr(provider, '_open', open_request)
    assert provider._recognize_with_key(b'audio', 'selected-key')['status'] == 'completed'
    assert len(calls) == 3


def test_collapsed_spacing_detector_flags_glued_vietnamese_and_ignores_normal_text():
    from providers.asr.gemini_transcript import has_collapsed_spacing, parse_response

    assert has_collapsed_spacing("QAtáchriêngralàcómộtcáianhQAmanagersẽtakecarehết") is True
    assert has_collapsed_spacing("Và nó quản lý theo release version, internationalization và https://example.com/very_long_url_path") is False
    assert has_collapsed_spacing("user_name_very_long_identifier@example.com") is False

    glued_payload = {
        "steps": [{
            "type": "model_output",
            "content": [{
                "text": "QAtáchriêngralàcómộtcáianhQAmanager",
                "annotations": [{
                    "type": "word_info",
                    "text": "QAtáchriêngralàcómộtcáianhQAmanager",
                    "start_offset": "1.0s",
                    "end_offset": "4.0s",
                    "speaker": "1",
                }],
            }],
        }]
    }
    _, issues, _ = parse_response(glued_payload, 10.0)
    assert "collapsed_spacing" in issues
