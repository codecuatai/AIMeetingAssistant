"""Truy xuất nội dung cuộc họp: lexical."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from .models import RetrievedChunk


class LexicalRetriever:
    """Portable fallback retrieval used when a vector database is unavailable."""

    def __init__(self, rows: dict[str, list[RetrievedChunk]] | None = None) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.rows = rows or {}

    def replace(self, meeting_id: str, chunks: Iterable[RetrievedChunk]) -> None:
        """Thay toàn bộ tập đoạn đang dùng cho truy xuất theo từ khóa."""
        self.rows[meeting_id] = list(chunks)

    async def retrieve(self, meeting_id: str, question: str, limit: int = 8) -> Sequence[RetrievedChunk]:
        """Trả về retrieve từ lexical bộ truy xuất."""
        terms = {term.casefold() for term in question.split() if len(term) > 2}
        ranked = []
        for row in self.rows.get(meeting_id, []):
            score = sum(1 for term in terms if term in row.text.casefold()) / max(len(terms), 1)
            if score > 0:
                ranked.append(RetrievedChunk(row.source_ids, row.text, score))
        return sorted(ranked, key=lambda row: row.score, reverse=True)[:limit]
