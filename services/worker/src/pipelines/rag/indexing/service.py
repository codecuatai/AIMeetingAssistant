"""Tạo đoạn và chỉ mục tìm kiếm cuộc họp; triển khai nghiệp vụ qua các giao diện phụ thuộc."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pipelines.rag.indexing.chunker import TranscriptChunk, chunk_transcript


class RagIndexer:
    """Định nghĩa rag indexer cho thành phần này."""
    def __init__(self, embedding_provider, *, max_chars: int = 1200) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.embedding_provider = embedding_provider
        self.max_chars = max_chars

    def build(self, meeting_id: str, rows: list[tuple[str, str]]) -> tuple[list[TranscriptChunk], list[list[float]]]:
        """Tạo kết quả build từ dữ liệu đầu vào của rag indexer."""
        chunks = chunk_transcript(meeting_id, rows, max_chars=self.max_chars)
        embeddings = self.embedding_provider.embed([chunk.text for chunk in chunks])
        return chunks, embeddings

    @staticmethod
    def as_rows(chunks: Sequence[TranscriptChunk]) -> list[dict[str, Any]]:
        """Chuyển các đoạn đã lập chỉ mục thành hàng để lưu vào database."""
        return [{"chunkId": chunk.chunk_id, "meetingId": chunk.meeting_id, "sourceIds": list(chunk.source_ids), "text": chunk.text} for chunk in chunks]
