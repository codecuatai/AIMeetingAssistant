"""Không mất câu nói ngắn; không tự gộp giọng khi chưa có xác nhận."""

import pytest

from infrastructure.state import MemoryPipelineStateStore
from pipelines.runner import PipelineRunner
from pipelines.speaker_diarization.alignment import fill_short_unknown_gaps
from pipelines.speech_to_text.filters.filters import apply_filters
from pipelines.speech_to_text.models import TranscriptSegment, TranscriptWord


def test_short_vietnamese_interjection_survives_timestamp_rounding():
    row = TranscriptSegment("s2", 63.9, 64.7, "Không test luôn hả chị?", words=(
        TranscriptWord(63.9, 64.1, "Không"), TranscriptWord(64.1, 64.7, "test luôn hả chị?"),
    ))
    result = apply_filters([row])
    assert result == [row]
    assert result[0].words == row.words


@pytest.mark.parametrize("start,end", [(0, 0), (1, 0), (0, float("nan")), (0, float("inf"))])
def test_invalid_timestamps_are_still_rejected(start, end):
    assert apply_filters([TranscriptSegment("s1", start, end, "Xin chào")]) == []


def test_unusual_rate_is_audited_instead_of_silently_deleting_text():
    row = TranscriptSegment("s1", 0, 0.1, "Một đoạn lời nói quá dài không thể đọc hết trong khoảng thời gian rất ngắn như vậy")
    audit = []
    assert apply_filters([row], audit=audit) == [row]
    assert audit == [{"sourceId": "s1", "action": "keep", "reason": "unusual_speech_rate_or_repetition"}]


def test_video11_fast_vietnamese_sentence_is_not_deleted():
    row = TranscriptSegment("s5", 153, 156.31,
        "Chờ chờ em một chút, cái cây của chị là giống y chang cây của nhà em bên này á.")
    assert apply_filters([row]) == [row]


def test_signature_inside_a_real_sentence_does_not_erase_the_turn():
    row = TranscriptSegment("s1", 0, 5, "Bạn ấy nói hãy đăng ký kênh rồi chuyển sang nội dung cuộc họp.")
    assert apply_filters([row]) == [row]


def test_manual_aliases_apply_on_retry_in_same_revision_and_preserve_evidence():
    runner = object.__new__(PipelineRunner)
    runner.state = MemoryPipelineStateStore()
    rows = [{"sourceId": "s1", "startTime": 63.9, "endTime": 64.7, "text": "Không test luôn hả chị?", "speakerLabel": "SPEAKER_01"}]
    # Giữ nguyên speaker của model khi chưa có xác nhận, dù câu rất ngắn.
    assert runner._correct_speakers("meeting", 1, rows) == rows
    runner.state.complete("meeting", 1, "SPEAKER_CORRECTIONS", {"aliases": {"SPEAKER_01": "SPEAKER_02"}})
    corrected = runner._correct_speakers("meeting", 1, rows)
    assert corrected == [{**rows[0], "speakerLabel": "SPEAKER_02"}]
    assert rows[0]["speakerLabel"] == "SPEAKER_01"
    # Nhãn có thể đổi khi nhận dạng lại toàn bộ, nên không mang gộp sang revision mới.
    assert runner._correct_speakers("meeting", 2, rows) == rows


def test_single_utterance_override_does_not_relabel_its_neighbors():
    runner = object.__new__(PipelineRunner)
    runner.state = MemoryPipelineStateStore()
    rows = [
        {"sourceId": "s1", "text": "Câu hỏi", "speakerLabel": "SPEAKER_00"},
        {"sourceId": "s2", "text": "Không test luôn hả chị?", "speakerLabel": "SPEAKER_00"},
        {"sourceId": "s3", "text": "Trả lời", "speakerLabel": "SPEAKER_00"},
    ]
    runner.state.complete("meeting", 1, "SPEAKER_CORRECTIONS", {"utterances": {"s2": "SPEAKER_02"}})
    corrected = runner._correct_speakers("meeting", 1, rows)
    assert [row["speakerLabel"] for row in corrected] == ["SPEAKER_00", "SPEAKER_02", "SPEAKER_00"]
    assert rows[1]["speakerLabel"] == "SPEAKER_00"


def test_utterance_fingerprint_prevents_relabeling_a_different_segment_after_retry():
    runner = object.__new__(PipelineRunner)
    runner.state = MemoryPipelineStateStore()
    saved = {"speakerLabel": "SPEAKER_02", "text": "Không test luôn hả chị?", "startTime": 64.0, "endTime": 64.8}
    runner.state.complete("meeting", 1, "SPEAKER_CORRECTIONS", {"utterances": {"s2": saved}})
    original = {"sourceId": "s2", "text": saved["text"], "startTime": 64.0,
                "endTime": 64.8, "speakerLabel": "SPEAKER_00"}
    assert runner._correct_speakers("meeting", 1, [original])[0]["speakerLabel"] == "SPEAKER_02"
    changed = {**original, "text": "Một câu khác", "startTime": 70.0, "endTime": 72.0}
    assert runner._correct_speakers("meeting", 1, [changed])[0]["speakerLabel"] == "SPEAKER_00"


def test_isolated_short_question_is_not_absorbed_into_surrounding_speaker():
    rows = [
        {"sourceId": "s1", "startTime": 10.0, "endTime": 63.6, "speakerLabel": "SPEAKER_00"},
        {"sourceId": "s2", "startTime": 64.0, "endTime": 64.8, "speakerLabel": "SPEAKER_UNKNOWN"},
        {"sourceId": "s3", "startTime": 65.3, "endTime": 120.2, "speakerLabel": "SPEAKER_00"},
    ]
    assert fill_short_unknown_gaps(rows) == rows


def test_subword_unknown_gap_can_still_be_smoothed():
    rows = [
        {"startTime": 0.0, "endTime": 1.0, "speakerLabel": "SPEAKER_00"},
        {"startTime": 1.1, "endTime": 1.2, "speakerLabel": "SPEAKER_UNKNOWN"},
        {"startTime": 1.3, "endTime": 2.0, "speakerLabel": "SPEAKER_00"},
    ]
    assert fill_short_unknown_gaps(rows)[1]["speakerLabel"] == "SPEAKER_00"
