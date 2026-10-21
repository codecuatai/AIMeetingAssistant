"""Tạo đoạn và chỉ mục tìm kiếm cuộc họp; định nghĩa giao diện giữa nghiệp vụ và adapter."""

from typing import Protocol

from .chunker import TranscriptChunk


class EmbeddingIndexer(Protocol):
    """Định nghĩa giao diện cho vector biểu diễn indexer để thay thế adapter mà không đổi nghiệp vụ."""
    # Xử lý chỉ mục và cập nhật trạng thái cho bước tiếp theo.
    def index(self, chunks: list[TranscriptChunk]) -> int: ...
