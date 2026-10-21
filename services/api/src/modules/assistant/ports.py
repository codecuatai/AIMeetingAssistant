"""Ranh giới hỏi đáp dựa trên dữ liệu cuộc họp; định nghĩa giao diện giữa nghiệp vụ và adapter."""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    """Biểu diễn retrieved đoạn dữ liệu và các trường dữ liệu liên quan."""
    source_ids: tuple[str, ...]
    text: str
    score: float


class MeetingRetriever(Protocol):
    """Định nghĩa giao diện cho cuộc họp bộ truy xuất để thay thế adapter mà không đổi nghiệp vụ."""
    # Trả về retrieve từ cuộc họp bộ truy xuất.
    async def retrieve(self, meeting_id: str, question: str, *, limit: int = 8) -> Sequence[RetrievedChunk]: ...


class CitedAnswerGenerator(Protocol):
    """Định nghĩa giao diện cho cited câu trả lời generator để thay thế adapter mà không đổi nghiệp vụ."""
    # Tạo kết quả câu trả lời từ dữ liệu đầu vào của cited câu trả lời generator.
    async def answer(self, question: str, context: Sequence[RetrievedChunk]) -> AsyncIterator[str]: ...
