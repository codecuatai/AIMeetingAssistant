"""Kiểm thử các thành phần worker: worker components."""

from __future__ import annotations

import io
import json
import math
import struct
import wave
from datetime import UTC, datetime
from uuid import uuid4

from agents.verifier.grounding import GroundingVerifier
from infrastructure.state import MemoryPipelineStateStore
from infrastructure.storage import MemoryObjectStore
from pipelines.audio_preprocessing.vad import detect_voice_spans
from pipelines.exports.renderers import render_json, render_markdown, render_pdf
from pipelines.rag.indexing.service import RagIndexer
from pipelines.speech_to_text.models import TranscriptSegment
from pipelines.runner import PipelineRunner
from core.config import WorkerSettings
from providers.asr.sidecar import SidecarAsrProvider
from providers.asr.openai_compatible import OpenAICompatibleAsrProvider
from providers.asr.factory import build_asr_provider
from providers.asr.faster_whisper import FasterWhisperAsrProvider
from providers.diarization.energy import EnergyDiarizationProvider
from providers.embeddings.hashing import HashingEmbeddingProvider
from providers.llm.config import LlmSettings
from providers.llm.factory import build_llm_provider
from providers.llm.openai_compatible import OpenAICompatibleStructuredLlm


def _wav_with_voice() -> bytes:
    """Tạo mẫu WAV có tiếng nói để kiểm thử pipeline âm thanh."""
    samples = []
    for index in range(16_000):
        seconds = index / 16_000
        samples.append(0.4 * math.sin(2 * math.pi * 220 * seconds) if 0.2 <= seconds < 0.8 else 0.0)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(16_000)
        writer.writeframes(b"".join(struct.pack("<h", int(sample * 32767)) for sample in samples))
    return buffer.getvalue()


def test_sidecar_asr_and_energy_diarization_are_local() -> None:
    """Kiểm tra sidecar asr and energy diarization are cục bộ theo hợp đồng của hệ thống."""
    store = MemoryObjectStore()
    store.put("normalized.wav", _wav_with_voice(), content_type="audio/wav")
    store.put(
        "normalized.wav.transcript.json",
        json.dumps([{"sourceId": "s1", "startTime": 0.2, "endTime": 0.8, "text": "Chốt giữ nguyên API."}]).encode(),
        content_type="application/json",
    )
    segments = SidecarAsrProvider(store).transcribe("normalized.wav", [])
    assert segments[0].source_id == "s1"
    assert detect_voice_spans(store.get("normalized.wav"))
    assert EnergyDiarizationProvider(store).diarize("normalized.wav")[0].speaker_label == "SPEAKER_00"


def test_cloud_provider_factories_support_groq_and_gemini() -> None:
    """Kiểm tra đám mây nhà cung cấp factories support groq and gemini theo hợp đồng của hệ thống."""
    asr = build_asr_provider(
        WorkerSettings(asr_provider="groq", asr_api_key="test-key", asr_base_url="", asr_model="whisper-large-v3-turbo"),
        MemoryObjectStore(),
    )
    llm = build_llm_provider(
        LlmSettings(
            provider="gemini",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            api_key="test-key",
            model="gemini-3.5-flash",
        )
    )
    assert isinstance(asr, OpenAICompatibleAsrProvider)
    assert asr.base_url == "https://api.groq.com/openai/v1"
    assert isinstance(llm, OpenAICompatibleStructuredLlm)


def test_meeting_model_setting_overrides_system_llm_model(monkeypatch) -> None:
    """Kiểm tra cuộc họp mô hình setting overrides system mô hình ngôn ngữ mô hình theo hợp đồng của hệ thống."""
    monkeypatch.setenv("LLM_MODEL", "gemini-2.5-flash")
    monkeypatch.setenv("MEETING_LLM_MODEL", "wrong-legacy-model")
    monkeypatch.setenv("LLM_LOCAL_MODEL", "local-profile-model")
    assert LlmSettings().model == "local-profile-model"


def test_llm_request_timeout_is_configurable(monkeypatch) -> None:
    monkeypatch.setenv("LLM_REQUEST_TIMEOUT_SECONDS", "180")
    provider = build_llm_provider(
        LlmSettings(provider="openai_compatible", base_url="http://localhost:11434/v1", api_key="ollama", model="local")
    )
    assert provider.request_timeout_seconds == 180


def test_local_asr_factory_is_lazy_and_model_swappable() -> None:
    """Kiểm tra cục bộ asr factory is lazy and mô hình swappable theo hợp đồng của hệ thống."""
    provider = build_asr_provider(
        WorkerSettings(
            asr_provider="faster_whisper",
            asr_model="small",
            asr_model_dir="models/asr",
            asr_device="cpu",
            asr_compute_type="int8",
        ),
        MemoryObjectStore(),
    )
    assert isinstance(provider, FasterWhisperAsrProvider)
    assert provider.model == "small"
    assert provider._model is None


def test_cloud_asr_splits_large_wav_without_running_a_local_model() -> None:
    """Kiểm tra đám mây asr splits large WAV without running a cục bộ mô hình theo hợp đồng của hệ thống."""
    provider = OpenAICompatibleAsrProvider(
        base_url="https://api.groq.com/openai/v1",
        api_key="test-key",
        model="whisper-large-v3-turbo",
        max_file_bytes=1_000_000,
        store=MemoryObjectStore(),
    )
    provider.max_file_bytes = 1_000
    chunks = provider._chunks(_wav_with_voice())
    assert len(chunks) > 1
    assert chunks[1][0] < chunks[0][0] + chunks[0][2]
    assert sum(item[2] for item in chunks) > 1.0


def test_cloud_asr_merges_duplicate_segments_from_chunk_overlap() -> None:
    """Kiểm tra đám mây asr merges duplicate segments từ đoạn dữ liệu overlap theo hợp đồng của hệ thống."""
    merged = OpenAICompatibleAsrProvider._merge_segments(
        [
            TranscriptSegment("s1", 0.0, 2.0, "Hello from the meeting", 0.9),
            TranscriptSegment("s1", 1.5, 2.5, "Hello from the meeting", 0.8),
            TranscriptSegment("s1", 3.0, 4.0, "Next sentence", 0.9),
        ]
    )
    assert [segment.source_id for segment in merged] == ["s1", "s2"]
    assert [segment.text for segment in merged] == ["Hello from the meeting", "Next sentence"]
    assert merged[0].start_time == 0.0
    assert merged[0].end_time == 2.5


def test_grounding_verifier_rejects_unsupported_claim() -> None:
    """Kiểm tra grounding verifier rejects unsupported claim theo hợp đồng của hệ thống."""
    proposal = {
        "decisions": [
            {"decisionId": "d1", "status": "FINAL", "statement": "Chốt giữ nguyên API.", "sourceIds": ["s1"], "exactQuote": "Chốt giữ nguyên API."},
            {"decisionId": "d2", "status": "FINAL", "statement": "Không có bằng chứng", "sourceIds": ["s1"], "exactQuote": "Hoàn toàn khác."},
        ],
        "actionItems": [],
    }
    verified, rejected = GroundingVerifier().verify(proposal, [{"sourceId": "s1", "startTime": 0.0, "endTime": 1.0, "text": "Chốt giữ nguyên API."}])
    assert [item["decisionId"] for item in verified["decisions"]] == ["d1"]
    assert rejected[0]["itemId"] == "d2"


def test_grounding_verifier_normalizes_integer_and_bracketed_source_ids() -> None:
    """Kiểm tra GroundingVerifier tự động chuẩn hóa sourceIds dạng số hoặc trong ngoặc [sN]."""
    proposal = {
        "decisions": [
            {"decisionId": "d1", "status": "FINAL", "statement": "Chốt giữ nguyên API.", "sourceIds": [1], "exactQuote": "Chốt giữ nguyên API."},
        ],
        "actionItems": [
            {"taskId": "t1", "taskDescription": "Kiểm thử API", "assignee": "Tester", "sourceIds": [2], "exactQuote": "Tester viết tiếp test case"},
            {"taskId": "t2", "taskDescription": "Chưa giao ai", "assignee": "null", "sourceIds": ["[s2]"], "exactQuote": "Tester viết tiếp test case"},
        ],
        "discussionItems": [
            {
                "topicId": "top1",
                "title": "Chủ đề API",
                "discussion": "Bàn về API.",
                "status": "INFORMATIONAL",
                "evidence": [{"sourceId": 1, "exactQuote": "Chốt giữ nguyên API."}],
            }
        ]
    }
    utterances = [
        {"sourceId": "s1", "startTime": 0.0, "endTime": 1.0, "text": "Chốt giữ nguyên API."},
        {"sourceId": "s2", "startTime": 1.5, "endTime": 3.0, "text": "Tester viết tiếp test case"},
    ]
    verified, rejected = GroundingVerifier().verify(proposal, utterances)
    assert len(verified["decisions"]) == 1
    assert verified["decisions"][0]["sourceIds"] == ["s1"]
    assert len(verified["actionItems"]) == 2
    assert verified["actionItems"][0]["assignee"] == "Tester"
    assert verified["actionItems"][0]["isUnassigned"] is False
    assert verified["actionItems"][1]["assignee"] is None
    assert verified["actionItems"][1]["isUnassigned"] is True
    assert len(verified["discussionItems"]) == 1


def test_pipeline_state_is_idempotent_and_rag_is_deterministic() -> None:
    """Kiểm tra pipeline trạng thái is idempotent and rag is deterministic theo hợp đồng của hệ thống."""
    state = MemoryPipelineStateStore()
    assert state.start("m1", 1, "MEDIA_INGESTION")
    state.complete("m1", 1, "MEDIA_INGESTION", {"ok": True})
    assert not state.start("m1", 1, "MEDIA_INGESTION")
    indexer = RagIndexer(HashingEmbeddingProvider(32), max_chars=20)
    chunks, embeddings = indexer.build("m1", [("s1", "API gateway"), ("s2", "database migration")])
    assert chunks and len(embeddings[0]) == 32
    assert embeddings == indexer.build("m1", [("s1", "API gateway"), ("s2", "database migration")])[1]


def test_exports_are_available_in_all_readme_formats() -> None:
    """Kiểm tra exports are available in toàn bộ readme formats theo hợp đồng của hệ thống."""
    meeting = {"title": "Sprint", "meetingId": "m1"}
    summary = {"executiveSummary8Groups": {"overview": "Overview", "technicalTopics": [], "finalDecisions": [], "tentativeDecisions": [], "unresolvedIssues": [], "actionItems": [], "unassignedAlerts": [], "lateJoinerBriefing": ""}}
    assert render_json(summary).startswith(b"{")
    assert b"# Sprint" in render_markdown(meeting, summary)
    assert render_pdf(meeting, summary).startswith(b"%PDF-1.4")


class _FakeMeetingStore:
    """Triển khai fake cuộc họp store và quản lý các thao tác liên quan."""
    def __init__(self, meeting_id: str, asset: dict[str, object]) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.data = {meeting_id: {"meetingId": meeting_id, "anchorDatetime": datetime.now(UTC).isoformat(), "operationalMode": "HYBRID_AUDIT", "revision": 1}}
        self.assets_by_meeting = {meeting_id: [asset]}
        self.utterance_rows: list[dict[str, object]] = []
        self.summary: dict[str, object] | None = None
        self.chunks: list[dict[str, object]] = []

    def meeting(self, meeting_id: str) -> dict[str, object]:
        """Đọc metadata cuộc họp để pipeline xác định media và revision."""
        return self.data[meeting_id]

    def assets(self, meeting_id: str, kind: str | None = None) -> list[dict[str, object]]:
        """Liệt kê metadata các tài sản gắn với cuộc họp."""
        rows = self.assets_by_meeting[meeting_id]
        return [row for row in rows if kind is None or row["kind"] == kind]

    def update_status(self, meeting_id: str, status: str, revision: int) -> None:
        """Lưu trạng thái trong kho dữ liệu của thành phần."""
        self.data[meeting_id]["status"] = status

    def replace_utterances(self, meeting_id: str, rows: list[dict[str, object]]) -> None:
        """Lưu utterances trong kho dữ liệu của thành phần."""
        self.utterance_rows = rows

    def save_asset(self, meeting_id: str, asset: dict[str, object]) -> None:
        """Lưu tài sản trong kho dữ liệu của thành phần."""
        self.assets_by_meeting[meeting_id].append(asset)

    def save_summary(self, meeting_id: str, summary: dict[str, object], rejected: list[dict[str, str]]) -> None:
        """Lưu biên bản trong kho dữ liệu của thành phần."""
        self.summary = summary

    def save_chunks(self, meeting_id: str, chunks: list[dict[str, object]], embeddings: list[list[float]]) -> None:
        """Lưu chunks trong kho dữ liệu của thành phần."""
        self.chunks = chunks


def test_pipeline_runner_executes_all_stages_with_offline_adapters(monkeypatch) -> None:
    """Kiểm tra pipeline runner executes toàn bộ stages with offline adapters theo hợp đồng của hệ thống."""
    monkeypatch.setenv("LLM_LOCAL_PROVIDER", "heuristic")
    monkeypatch.setenv("ENABLE_LLM_FEATURES", "false")
    meeting_id = str(uuid4())
    original_key = f"meetings/{meeting_id}/original/audio.wav"
    store = MemoryObjectStore()
    store.put(original_key, _wav_with_voice(), content_type="audio/wav")
    store.put(
        f"{original_key}.transcript.json",
        json.dumps([
            {"sourceId": "s1", "startTime": 0.2, "endTime": 1.0, "text": "Chốt giữ nguyên API."},
            {"sourceId": "s2", "startTime": 1.0, "endTime": 2.0, "text": "Lan sẽ cập nhật API."},
        ]).encode(),
        content_type="application/json",
    )
    meetings = _FakeMeetingStore(meeting_id, {"assetId": str(uuid4()), "kind": "ORIGINAL_MEDIA", "objectKey": original_key})
    runner = PipelineRunner(
        settings=WorkerSettings(object_storage_backend="memory", state_backend="memory", asr_provider="sidecar"),
        store=store,
        state=MemoryPipelineStateStore(),
        meetings=meetings,
    )

    class _PassthroughNormalizer:
        """Định nghĩa passthrough normalizer cho thành phần này."""
        def process_stage(self, payload: bytes, filename: str, stage: str) -> tuple[bytes, str]:
            """Xử lý process giai đoạn và cập nhật trạng thái cho bước tiếp theo."""
            return _wav_with_voice(), "sha256"

        def normalize(self, payload: bytes, filename: str) -> tuple[bytes, str]:
            """Tạo kết quả chuẩn hóa từ dữ liệu đầu vào của passthrough normalizer."""
            return _wav_with_voice(), "sha256"

    runner.normalizer = _PassthroughNormalizer()
    result = runner.run(meeting_id)
    assert result["status"] == "VERIFIED_READY"
    assert result["transcriptCount"] == 2
    assert result["ragChunks"] == 1
    assert meetings.summary is not None
    assert meetings.summary["executiveSummary8Groups"]["finalDecisions"]
    assert runner.state.get(meeting_id, 1, "INTELLIGENCE").status == "COMPLETED"
    assert runner.state.get(meeting_id, 1, "RAG_INDEXING").status == "COMPLETED"
    assert [asset["kind"] for asset in meetings.assets_by_meeting[meeting_id]] == [
        "ORIGINAL_MEDIA",
        "ECHO_REDUCED_AUDIO",
        "NOISE_REDUCED_AUDIO",
        "VOICE_ACTIVITY_AUDIO",
        "NORMALIZED_AUDIO",
        "PEAKS",
    ]


def test_api_mode_runs_all_ai_stages_without_local_model_initialization(monkeypatch) -> None:
    """Một biến chuyển toàn bộ pipeline sang API, không tải weights local."""
    from urllib import request
    from providers.diarization.nemotron import NemotronDiarizationProvider
    from providers.diarization.pyannote import PyannoteDiarizationProvider

    for key, value in {
        "AI_MODE": "api_key", "ASR_API_PROVIDER": "openai_compatible", "ASR_API_MODEL": "speech-model",
        "ASR_API_BASE_URL": "https://speech.test/v1", "ASR_API_KEY": "asr-test",
        "DIARIZATION_API_PROVIDER": "pyannoteai", "DIARIZATION_API_BASE_URL": "https://diar.test/v1",
        "DIARIZATION_API_KEY": "diar-test", "LLM_API_PROVIDER": "gemini",
        "LLM_API_MODEL": "gemini-3.5-flash-lite", "LLM_API_KEY": "llm-test",
    }.items():
        monkeypatch.setenv(key, value)

    def forbidden(*args, **kwargs):
        raise AssertionError("API mode không được khởi tạo provider local")

    for local_class in (FasterWhisperAsrProvider, NemotronDiarizationProvider, PyannoteDiarizationProvider):
        monkeypatch.setattr(local_class, "__init__", forbidden)

    text = "Chốt giữ nguyên API."
    endpoints = []

    def remote(req, timeout):
        endpoints.append(req.full_url)
        if req.full_url.endswith("/audio/transcriptions"):
            payload = {"segments": [{"start": 0.2, "end": 1.5, "text": text}]}
        elif req.full_url.endswith("/media/input"):
            payload = {"url": "https://upload.test/audio"}
        elif req.method == "PUT":
            payload = {}
        elif req.full_url.endswith("/diarize"):
            payload = {"jobId": "job-1"}
        elif "/jobs/" in req.full_url:
            payload = {"status": "succeeded", "output": {"exclusiveDiarization": [{"start": 0, "end": 2, "speaker": "A"}]}}
        else:
            assert req.full_url.endswith("/chat/completions")
            body = json.loads(req.data)
            assert body["model"] == "gemini-3.5-flash-lite"
            assert "temperature" not in body
            proposal = {"schemaVersion": "1.0.0", "overview": text, "discussionItems": [
                {"topicId": "TOP-1", "title": "Giữ nguyên API", "discussion": text,
                 "outcome": "Giữ nguyên API", "status": "DECIDED", "outcomeSourceId": "s1",
                 "evidence": [{"sourceId": "s1", "exactQuote": text}], "coveredSourceIds": ["s1"]},
            ], "decisions": [
                {"decisionId": "DEC-1", "status": "FINAL", "statement": "Giữ nguyên API.", "sourceIds": ["s1"], "exactQuote": text},
            ], "actionItems": []}
            payload = {"choices": [{"message": {"content": json.dumps(proposal)}}]}
        return io.BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(request, "urlopen", remote)
    meeting_id = str(uuid4())
    original_key = f"meetings/{meeting_id}/original/audio.wav"
    store = MemoryObjectStore()
    store.put(original_key, _wav_with_voice(), content_type="audio/wav")
    meetings = _FakeMeetingStore(meeting_id, {"assetId": str(uuid4()), "kind": "ORIGINAL_MEDIA", "objectKey": original_key})
    runner = PipelineRunner(settings=WorkerSettings(object_storage_backend="memory", state_backend="memory"), store=store, state=MemoryPipelineStateStore(), meetings=meetings)

    class Normalizer:
        def process_stage(self, payload, filename, stage):
            return _wav_with_voice(), "sha256"

        def normalize(self, payload, filename):
            return _wav_with_voice(), "sha256"

    runner.normalizer = Normalizer()
    result = runner.run(meeting_id)
    assert result["status"] == "VERIFIED_READY"
    assert result["summary"]["executiveSummary8Groups"]["finalDecisions"]
    assert result["summary"]["executiveSummary8Groups"]["discussionItems"][0]["title"] == "Giữ nguyên API"
    assert result["ragChunks"] == 1
    for stage in ("SPEECH_TO_TEXT", "SPEAKER_DIARIZATION", "INTELLIGENCE"):
        assert runner.state.get(meeting_id, 1, stage).output["_ai"]["mode"] == "api_key"
    assert any("speech.test" in url for url in endpoints)
    assert any("diar.test" in url for url in endpoints)
    assert not any("localhost" in url or "11434" in url or "8765" in url for url in endpoints)


def test_auto_pipeline_completes_on_quota_and_records_actual_local_providers(monkeypatch) -> None:
    from urllib import request
    from urllib.error import HTTPError
    from ai_runtime import resolve_profile
    from providers.asr.gemini import GeminiSpeechProvider

    profile = resolve_profile({
        "AI_MODE": "auto", "ASR_API_PROVIDER": "gemini", "DIARIZATION_API_PROVIDER": "gemini",
        "GEMINI_API_KEY": "test-key", "LLM_LOCAL_PROVIDER": "heuristic",
    })
    calls = []

    def quota(req, timeout):
        calls.append(req.full_url)
        raise HTTPError(req.full_url, 429, "quota", {}, None)

    def speech_quota(*args, **kwargs):
        raise HTTPError("https://api.test", 429, "quota", {}, None)

    monkeypatch.setattr(request, "urlopen", quota)
    monkeypatch.setattr(GeminiSpeechProvider, "transcribe", speech_quota)
    monkeypatch.setattr(FasterWhisperAsrProvider, "transcribe", lambda *a, **kw: [
        TranscriptSegment(source_id="s1", start_time=0.1, end_time=1.5, text="Chốt giữ nguyên API."),
    ])
    meeting_id = str(uuid4())
    original_key = f"meetings/{meeting_id}/original/audio.wav"
    store = MemoryObjectStore()
    store.put(original_key, _wav_with_voice(), content_type="audio/wav")
    meetings = _FakeMeetingStore(meeting_id, {"assetId": str(uuid4()), "kind": "ORIGINAL_MEDIA", "objectKey": original_key})
    runner = PipelineRunner(settings=WorkerSettings(**profile.as_settings(), object_storage_backend="memory", state_backend="memory"),
                            store=store, state=MemoryPipelineStateStore(), meetings=meetings)

    class Normalizer:
        def process_stage(self, payload, filename, stage):
            return _wav_with_voice(), "sha256"

        def normalize(self, payload, filename):
            return _wav_with_voice(), "sha256"

    runner.normalizer = Normalizer()
    assert runner.run(meeting_id)["status"] == "VERIFIED_READY"
    for stage, provider in (("SPEECH_TO_TEXT", "faster_whisper"), ("SPEAKER_DIARIZATION", "energy"), ("INTELLIGENCE", "heuristic")):
        metadata = runner.state.get(meeting_id, 1, stage).output["_ai"]
        assert metadata["mode"] == "auto"
        assert metadata["executionMode"] == "local"
        assert metadata["provider"] == provider
    assert len(calls) == 1  # Chỉ LLM API; diarization không gọi lại Gemini sau ASR quota.


def test_video_media_adds_audio_extraction_artifact() -> None:
    """Kiểm tra video tệp media adds âm thanh extraction artifact theo hợp đồng của hệ thống."""
    meeting_id = str(uuid4())
    original_key = f"meetings/{meeting_id}/original/video.mp4"
    store = MemoryObjectStore()
    store.put(original_key, b"\x00\x00\x00\x00ftyp" + b"\x00" * 32, content_type="video/mp4")
    meetings = _FakeMeetingStore(meeting_id, {"assetId": str(uuid4()), "kind": "ORIGINAL_MEDIA", "objectKey": original_key})
    runner = PipelineRunner(
        settings=WorkerSettings(object_storage_backend="memory", state_backend="memory", asr_provider="sidecar"),
        store=store,
        state=MemoryPipelineStateStore(),
        meetings=meetings,
    )

    class _PassthroughNormalizer:
        """Định nghĩa passthrough normalizer cho thành phần này."""
        def process_stage(self, payload: bytes, filename: str, stage: str) -> tuple[bytes, str]:
            """Xử lý process giai đoạn và cập nhật trạng thái cho bước tiếp theo."""
            return _wav_with_voice(), "sha256"

        def normalize(self, payload: bytes, filename: str) -> tuple[bytes, str]:
            """Tạo kết quả chuẩn hóa từ dữ liệu đầu vào của passthrough normalizer."""
            return _wav_with_voice(), "sha256"

    runner.normalizer = _PassthroughNormalizer()
    result = runner.run_media(meeting_id)

    assert result["media"]["mediaKind"] == "VIDEO"
    assert [asset["kind"] for asset in meetings.assets_by_meeting[meeting_id]] == [
        "ORIGINAL_MEDIA",
        "DECODED_AUDIO",
        "ECHO_REDUCED_AUDIO",
        "NOISE_REDUCED_AUDIO",
        "VOICE_ACTIVITY_AUDIO",
        "NORMALIZED_AUDIO",
        "PEAKS",
    ]


def test_pipeline_normalizes_noise_reduced_audio_not_vad_gated_audio() -> None:
    """Kiểm tra pipeline normalizes noise reduced âm thanh not vùng có tiếng nói gated âm thanh theo hợp đồng của hệ thống."""
    meeting_id = str(uuid4())
    original_key = f"meetings/{meeting_id}/original/audio.wav"
    store = MemoryObjectStore()
    store.put(original_key, b"original", content_type="audio/wav")
    meetings = _FakeMeetingStore(meeting_id, {"assetId": str(uuid4()), "kind": "ORIGINAL_MEDIA", "objectKey": original_key})
    runner = PipelineRunner(
        settings=WorkerSettings(object_storage_backend="memory", state_backend="memory", asr_provider="sidecar"),
        store=store,
        state=MemoryPipelineStateStore(),
        meetings=meetings,
    )
    normalize_input: tuple[bytes, str] | None = None

    class _CapturingNormalizer:
        """Định nghĩa capturing normalizer cho thành phần này."""
        def process_stage(self, payload: bytes, filename: str, stage: str) -> tuple[bytes, str]:
            """Xử lý process giai đoạn và cập nhật trạng thái cho bước tiếp theo."""
            return stage.encode(), stage

        def normalize(self, payload: bytes, filename: str) -> tuple[bytes, str]:
            """Tạo kết quả chuẩn hóa từ dữ liệu đầu vào của capturing normalizer."""
            nonlocal normalize_input
            normalize_input = (payload, filename)
            return _wav_with_voice(), "sha256"

    runner.normalizer = _CapturingNormalizer()
    runner._preprocess(
        meeting_id,
        1,
        meetings.assets(meeting_id, "ORIGINAL_MEDIA")[0],
        {"mediaKind": "AUDIO"},
    )

    assert normalize_input == (b"NOISE_REDUCED_AUDIO", "noise-reduced.wav")
