from worker.pipelines.audio_preprocessing.echo_gate import is_echo_frame
from worker.pipelines.audio_preprocessing.transcript_echo import is_duplicate_transcript
from worker.pipelines.audio_preprocessing.waveform import build_peaks
from worker.pipelines.media_ingestion.models import InvalidMedia, MediaKind
from worker.pipelines.media_ingestion.validator import detect_media_format
from worker.pipelines.meeting_pipeline import MeetingPipeline, PipelineStage
from worker.pipelines.rag.indexing.chunker import chunk_transcript
from worker.pipelines.speech_to_text.filters.filters import apply_filters
from worker.pipelines.speech_to_text.models import TranscriptSegment
from worker.providers.llm.heuristic import HeuristicStructuredLlm


def test_media_validator_accepts_wav_signature() -> None:
    payload = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 20
    result = detect_media_format(payload, "meeting.wav")
    assert result.media_kind == MediaKind.AUDIO
    assert result.detected_format == "wav"


def test_media_validator_accepts_browser_recording_webm_signature() -> None:
    result = detect_media_format(b"\x1a\x45\xdf\xa3" + b"\x00" * 20, "meeting.webm")
    assert result.media_kind == MediaKind.AUDIO
    assert result.detected_format == "webm"


def test_media_validator_uses_webm_content_type_to_detect_video() -> None:
    result = detect_media_format(
        b"\x1a\x45\xdf\xa3" + b"\x00" * 20,
        "meeting.webm",
        content_type="video/webm",
    )
    assert result.media_kind == MediaKind.VIDEO


def test_media_validator_rejects_extension_spoofing() -> None:
    try:
        detect_media_format(b"not-a-wav", "meeting.wav")
    except InvalidMedia:
        pass
    else:
        raise AssertionError("invalid media should be rejected")


def test_echo_and_duplicate_detection_are_deterministic() -> None:
    assert is_echo_frame([1, 2, 3], [1, 2, 3])
    assert is_duplicate_transcript("Rate Limiting API Gateway", "Rate Limiting API Gateway")


def test_waveform_has_requested_bucket_count() -> None:
    peaks = build_peaks([-1.0, 0.2, 0.5, 0.0], bucket_count=8)
    assert len(peaks) == 8
    assert max(peaks) == 1.0


def test_asr_filters_remove_hallucination_and_keep_terms() -> None:
    rows = [
        TranscriptSegment("s1", 0, 2, "refactor apii", 0.9),
        TranscriptSegment("s2", 3, 4, "Hãy đăng ký kênh", 0.9),
    ]
    filtered = apply_filters(rows, {"apii": "API"})
    assert [row.text for row in filtered] == ["refactor API"]


def test_rag_chunking_keeps_source_ids() -> None:
    chunks = chunk_transcript("mtg-1", [("s1", "A" * 10), ("s2", "B" * 10)], max_chars=15)
    assert [chunk.source_ids for chunk in chunks] == [("s1",), ("s2",)]


def test_pipeline_exposes_stable_stage_order() -> None:
    checkpoint = MeetingPipeline().plan("mtg-1")
    assert checkpoint.next_stage() == PipelineStage.MEDIA_INGESTION
    assert len(MeetingPipeline.stages) == 7


def test_heuristic_llm_returns_evidence_anchored_proposal() -> None:
    proposal = HeuristicStructuredLlm().generate(
        "extract",
        schema_name="meeting-output/1.0.0",
        context=["[s1] Chốt giữ nguyên schema.", "[s2] Lan sẽ cập nhật API."],
    )
    assert proposal["decisions"][0]["sourceIds"] == ["s1"]
    assert proposal["actionItems"][0]["sourceIds"] == ["s2"]
