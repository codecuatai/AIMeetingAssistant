from __future__ import annotations

from .indexing.service import RagIndexer
from .retrieval.lexical import LexicalRetriever
from .retrieval.models import RetrievedChunk


class MeetingRagService:
    def __init__(self, embedding_provider) -> None:
        self.indexer = RagIndexer(embedding_provider)
        self.retriever = LexicalRetriever()

    def index(self, meeting_id: str, rows: list[tuple[str, str]]) -> int:
        chunks, _ = self.indexer.build(meeting_id, rows)
        self.retriever.replace(meeting_id, [RetrievedChunk(chunk.source_ids, chunk.text, 1.0) for chunk in chunks])
        return len(chunks)

    async def retrieve(self, meeting_id: str, question: str, limit: int = 8) -> list[RetrievedChunk]:
        return list(await self.retriever.retrieve(meeting_id, question, limit))
