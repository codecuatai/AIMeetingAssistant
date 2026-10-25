"""Kiểm tra upload/job cloud bằng HTTP giả, không cần API key thật."""
import io
import json
from urllib.error import HTTPError, URLError

import pytest

from infrastructure.storage import MemoryObjectStore
from providers.diarization import pyannoteai as cloud


def provider(**options):
    store = MemoryObjectStore()
    store.put("audio.wav", b"audio-bytes", content_type="audio/wav")
    return cloud.PyannoteAiDiarizationProvider(
        store=store, base_url="https://api.pyannote.ai/v1", api_key="private-key", **options,
    )


def reply(payload):
    return io.BytesIO(json.dumps(payload).encode())


def test_upload_job_poll_and_cached_result_preserve_speaker_times(monkeypatch):
    instance = provider()
    calls = []

    def respond(req, timeout):
        calls.append((req.method, req.full_url))
        if req.full_url.endswith("/media/input"):
            assert json.loads(req.data)["url"].startswith("media://")
            return reply({"url": "https://upload.test/audio"})
        if req.method == "PUT":
            assert req.data == b"audio-bytes"
            assert req.get_header("Authorization") is None
            return reply({})
        assert req.get_header("Authorization") == "Bearer private-key"
        if req.full_url.endswith("/diarize"):
            assert json.loads(req.data)["minSpeakers"] == 2
            return reply({"jobId": "job-1", "status": "created"})
        return reply({"status": "succeeded", "output": {"exclusiveDiarization": [
            {"start": 0, "end": 1.5, "speaker": "A"}, {"start": 1.5, "end": 3, "speaker": "B"},
        ]}})

    monkeypatch.setattr(cloud.request, "urlopen", respond)
    turns = instance.diarize("audio.wav", min_speakers=2, max_speakers=4)
    assert [(turn.speaker_label, turn.start_time, turn.end_time) for turn in turns] == [("SPEAKER_00", 0, 1.5), ("SPEAKER_01", 1.5, 3)]
    assert len(calls) == 4
    assert instance.diarize("audio.wav", min_speakers=2, max_speakers=4) == turns
    assert len(calls) == 4


def test_retry_resumes_existing_job_after_network_error(monkeypatch):
    instance = provider()
    submitted = []
    polls = []

    def respond(req, timeout):
        if req.full_url.endswith("/media/input"):
            return reply({"url": "https://upload.test/audio"})
        if req.method == "PUT":
            return reply({})
        if req.full_url.endswith("/diarize"):
            submitted.append(True)
            return reply({"jobId": "job-1"})
        polls.append(True)
        if len(polls) == 1:
            raise URLError("private-provider-error")
        return reply({"status": "succeeded", "output": {"diarization": []}})

    monkeypatch.setattr(cloud.request, "urlopen", respond)
    with pytest.raises(RuntimeError, match="kết nối"):
        instance.diarize("audio.wav")
    assert instance.diarize("audio.wav") == []
    assert len(submitted) == 1


@pytest.mark.parametrize("status", [401, 403, 429, 500])
def test_http_failures_are_bounded_and_hide_provider_details(monkeypatch, status):
    instance = provider()
    calls = []

    def fail(req, timeout):
        calls.append(True)
        raise HTTPError(req.full_url, status, "private-key", {}, io.BytesIO(b"private-key"))

    monkeypatch.setattr(cloud.request, "urlopen", fail)
    monkeypatch.setattr(cloud.time, "sleep", lambda _: None)
    with pytest.raises(RuntimeError, match=str(status)) as failure:
        instance.diarize("audio.wav")
    assert "private-key" not in str(failure.value)
    assert len(calls) == (3 if status == 429 else 1)


@pytest.mark.parametrize("output", [None, {}, {"diarization": [{"start": 2, "end": 1, "speaker": "A"}]}, {"diarization": [{"start": float('nan'), "end": 1, "speaker": "A"}]}])
def test_invalid_cloud_results_are_rejected(output):
    with pytest.raises(RuntimeError, match="timestamp"):
        cloud.PyannoteAiDiarizationProvider._turns(output)


def test_rate_limit_respects_retry_after_header(monkeypatch):
    instance = provider()
    attempts, delays = [], []

    def fail(req, timeout):
        attempts.append(True)
        code = 429 if len(attempts) == 1 else 403
        raise HTTPError(req.full_url, code, "denied", {"Retry-After": "7"}, io.BytesIO())

    monkeypatch.setattr(cloud.request, "urlopen", fail)
    monkeypatch.setattr(cloud.time, "sleep", delays.append)
    with pytest.raises(RuntimeError, match="403"):
        instance.diarize("audio.wav")
    assert delays == [7]
