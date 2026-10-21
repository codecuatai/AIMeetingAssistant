"""Gán nhãn người nói theo thời gian; định nghĩa kiểu dữ liệu và ràng buộc của miền."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SpeakerTurn:
    """Biểu diễn người nói turn và các trường dữ liệu liên quan."""
    speaker_label: str
    start_time: float
    end_time: float


@dataclass(frozen=True, slots=True)
class AlignedSegment:
    """Biểu diễn đã căn chỉnh đoạn thoại và các trường dữ liệu liên quan."""
    source_id: str
    start_time: float
    end_time: float
    speaker_label: str | None


def overlap_seconds(left_start: float, left_end: float, right_start: float, right_end: float) -> float:
    """Tính số giây chồng lấp giữa hai khoảng thời gian."""
    return max(0.0, min(left_end, right_end) - max(left_start, right_start))
