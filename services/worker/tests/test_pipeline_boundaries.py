"""Kiểm thử các thành phần worker: pipeline boundaries."""

from pipelines.audio_preprocessing.echo_gate import is_echo_frame
from pipelines.audio_preprocessing.transcript_echo import is_duplicate_transcript
from pipelines.audio_preprocessing.waveform import build_peaks
from pipelines.media_ingestion.models import InvalidMedia, MediaKind
from pipelines.media_ingestion.validator import detect_media_format
from pipelines.meeting_pipeline import MeetingPipeline, PipelineStage
from pipelines.rag.indexing.chunker import chunk_transcript
from pipelines.speech_to_text.filters.filters import apply_filters
from pipelines.speech_to_text.models import TranscriptSegment
from providers.llm.heuristic import HeuristicStructuredLlm


def test_media_validator_accepts_wav_signature() -> None:
    """Kiểm tra tệp media validator accepts WAV signature theo hợp đồng của hệ thống."""
    payload = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 20
    result = detect_media_format(payload, "meeting.wav")
    assert result.media_kind == MediaKind.AUDIO
    assert result.detected_format == "wav"


def test_media_validator_accepts_browser_recording_webm_signature() -> None:
    """Kiểm tra tệp media validator accepts browser bản ghi âm webm signature theo hợp đồng của hệ thống."""
    result = detect_media_format(b"\x1a\x45\xdf\xa3" + b"\x00" * 20, "meeting.webm")
    assert result.media_kind == MediaKind.AUDIO
    assert result.detected_format == "webm"


def test_media_validator_uses_webm_content_type_to_detect_video() -> None:
    """Kiểm tra tệp media validator uses webm content type sang detect video theo hợp đồng của hệ thống."""
    result = detect_media_format(
        b"\x1a\x45\xdf\xa3" + b"\x00" * 20,
        "meeting.webm",
        content_type="video/webm",
    )
    assert result.media_kind == MediaKind.VIDEO


def test_media_validator_rejects_extension_spoofing() -> None:
    """Kiểm tra tệp media validator rejects extension spoofing theo hợp đồng của hệ thống."""
    try:
        detect_media_format(b"not-a-wav", "meeting.wav")
    except InvalidMedia:
        pass
    else:
        raise AssertionError("invalid media should be rejected")


def test_echo_and_duplicate_detection_are_deterministic() -> None:
    """Kiểm tra tiếng vọng and duplicate detection are deterministic theo hợp đồng của hệ thống."""
    assert is_echo_frame([1, 2, 3], [1, 2, 3])
    assert is_duplicate_transcript("Rate Limiting API Gateway", "Rate Limiting API Gateway")


def test_waveform_has_requested_bucket_count() -> None:
    """Kiểm tra dạng sóng has requested bucket count theo hợp đồng của hệ thống."""
    peaks = build_peaks([-1.0, 0.2, 0.5, 0.0], bucket_count=8)
    assert len(peaks) == 8
    assert max(peaks) == 1.0


def test_asr_filters_remove_hallucination_and_keep_terms() -> None:
    """Kiểm tra asr filters remove hallucination and keep terms theo hợp đồng của hệ thống."""
    rows = [
        TranscriptSegment("s1", 0, 2, "refactor apii", 0.9),
        TranscriptSegment("s2", 3, 4, "Hãy đăng ký kênh", 0.9),
    ]
    filtered = apply_filters(rows, {"apii": "API"})
    assert [row.text for row in filtered] == ["refactor API"]


def test_rag_chunking_keeps_source_ids() -> None:
    """Kiểm tra rag chunking keeps nguồn ids theo hợp đồng của hệ thống."""
    chunks = chunk_transcript("mtg-1", [("s1", "A" * 10), ("s2", "B" * 10)], max_chars=15)
    assert [chunk.source_ids for chunk in chunks] == [("s1",), ("s2",)]


def test_pipeline_exposes_stable_stage_order() -> None:
    """Kiểm tra pipeline exposes stable giai đoạn order theo hợp đồng của hệ thống."""
    checkpoint = MeetingPipeline().plan("mtg-1")
    assert checkpoint.next_stage() == PipelineStage.MEDIA_INGESTION
    assert len(MeetingPipeline.stages) == 7


def test_heuristic_llm_returns_evidence_anchored_proposal() -> None:
    """Kiểm tra heuristic mô hình ngôn ngữ returns bằng chứng anchored proposal theo hợp đồng của hệ thống."""
    proposal = HeuristicStructuredLlm().generate(
        "extract",
        schema_name="meeting-output/1.0.0",
        context=["[s1] Chốt giữ nguyên schema.", "[s2] Lan sẽ cập nhật API."],
    )
    assert proposal["decisions"][0]["sourceIds"] == ["s1"]
    assert proposal["actionItems"][0]["sourceIds"] == ["s2"]
