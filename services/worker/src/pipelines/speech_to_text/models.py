"""Hợp đồng bản chép lời từ âm thanh; định nghĩa kiểu dữ liệu và ràng buộc của miền."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TranscriptWord:
    """Một từ ASR cùng khoảng thời gian dùng để căn chỉnh với lượt nói."""

    start_time: float
    end_time: float
    text: str


@dataclass(frozen=True, slots=True)
class TranscriptSegment:
    """Biểu diễn bản chép lời đoạn thoại và các trường dữ liệu liên quan."""
    source_id: str
    start_time: float
    end_time: float
    text: str
    confidence: float | None = None
    is_retracted: bool = False
    words: tuple[TranscriptWord, ...] = ()
