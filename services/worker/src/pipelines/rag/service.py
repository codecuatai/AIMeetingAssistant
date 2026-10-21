"""Điều phối tìm kiếm nội dung cuộc họp; triển khai nghiệp vụ qua các giao diện phụ thuộc."""

from __future__ import annotations

from .indexing.service import RagIndexer
from .retrieval.lexical import LexicalRetriever
from .retrieval.models import RetrievedChunk


class MeetingRagService:
    """Triển khai cuộc họp rag service và quản lý các thao tác liên quan."""
    def __init__(self, embedding_provider) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.indexer = RagIndexer(embedding_provider)
        self.retriever = LexicalRetriever()

    def index(self, meeting_id: str, rows: list[tuple[str, str]]) -> int:
        """Chia transcript, tạo vector và lưu các đoạn vào chỉ mục tìm kiếm."""
        chunks, _ = self.indexer.build(meeting_id, rows)
        self.retriever.replace(meeting_id, [RetrievedChunk(chunk.source_ids, chunk.text, 1.0) for chunk in chunks])
        return len(chunks)

    async def retrieve(self, meeting_id: str, question: str, limit: int = 8) -> list[RetrievedChunk]:
        """Trả về retrieve từ cuộc họp rag service."""
        return list(await self.retriever.retrieve(meeting_id, question, limit))
