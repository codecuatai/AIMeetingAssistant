"""Không mất câu nói ngắn; không tự gộp giọng khi chưa có xác nhận."""

import pytest

from infrastructure.state import MemoryPipelineStateStore
from pipelines.runner import PipelineRunner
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
