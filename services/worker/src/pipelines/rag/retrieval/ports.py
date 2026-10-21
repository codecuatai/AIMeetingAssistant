"""Truy xuất nội dung cuộc họp; định nghĩa giao diện giữa nghiệp vụ và adapter."""

from collections.abc import Sequence
from typing import Protocol

from .models import RetrievedChunk


class Retriever(Protocol):
    """Định nghĩa giao diện cho bộ truy xuất để thay thế adapter mà không đổi nghiệp vụ."""
    # Trả về retrieve từ bộ truy xuất.
    async def retrieve(self, meeting_id: str, question: str, limit: int = 8) -> Sequence[RetrievedChunk]: ...
