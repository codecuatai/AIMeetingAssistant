"""RagService điều phối trọn gói pipeline RAG Pro cho cuộc họp."""

from __future__ import annotations

from typing import Any
from sqlalchemy.ext.asyncio import AsyncEngine

from ai_runtime.embeddings import EmbeddingProvider, build_embedding_provider
from core.config import Settings
from modules.intelligence.chat import answer_from_evidence

from .chunker import SpeakerAwareChunker
from .hybrid_retriever import HybridRetriever
from .query_rewriter import rewrite_conversational_query
from .reranker import SemanticReRanker
from .router import GREETING_RESPONSE, is_greeting_or_chitchat


class RagService:
    """Dịch vụ RAG Pro điều phối Intent -> Rewrite -> Hybrid Retrieve -> Re-rank -> Grounded Answer."""

    def __init__(
        self,
        settings: Settings,
        engine: AsyncEngine | None = None,
        embedder: EmbeddingProvider | None = None,
    ) -> None:
        self.settings = settings
        self.engine = engine
        provider_name = getattr(settings, "embedding_provider", "hashing")
        if settings.ai_mode == "api_key" or (settings.ai_mode == "auto" and settings.gemini_api_keys):
            provider_name = "gemini"

        self.embedder = embedder or build_embedding_provider(
            provider_name=provider_name,
            dimension=getattr(settings, "embedding_dimension", 1536),
            gemini_api_keys=getattr(settings, "gemini_api_keys", ()),
            base_url=getattr(settings, "llm_base_url", ""),
            model="gemini-embedding-001",
            api_key=getattr(settings, "llm_api_key", ""),
        )
        self.chunker = SpeakerAwareChunker(max_chars=800, overlap_turns=1)
        self.retriever = HybridRetriever(embedder=self.embedder, engine=self.engine, chunker=self.chunker)
        self.reranker = SemanticReRanker(top_k=6)

    async def answer(
        self,
        meeting_id: str,
        question: str,
        utterances: list[dict[str, Any]],
        chat_history: list[dict[str, str]] | None = None,
        limit: int = 6,
        settings: Settings | None = None,
    ) -> tuple[str, list[dict[str, Any]]]:
        """Xử lý toàn bộ luồng RAG Pro và trả lời có trích dẫn."""
        effective_settings = settings or self.settings

        # 1. Intent Classifier: Kiểm tra xem có phải lời chào hỏi xã giao
        if is_greeting_or_chitchat(question):
            return GREETING_RESPONSE, []

        if not utterances:
            return "Chưa có dữ liệu bản ghi lời thoại của cuộc họp này để trả lời.", []

        # 2. Multi-turn Conversational Query Rewriting
        effective_query = rewrite_conversational_query(question, chat_history)

        # 3. Hybrid Retrieval (Dense Vector + Sparse Keyword Search qua RRF)
        candidates = await self.retriever.retrieve(
            meeting_id=meeting_id,
            query=effective_query,
            utterances=utterances,
            limit=25,
        )

        # 4. Cross-Encoder Semantic Re-Ranking
        top_citations = self.reranker.rerank(
            query=effective_query,
            candidates=candidates,
        )

        if not top_citations:
            top_citations = candidates[:limit]

        # 5. Grounded Generation với kiểm chứng trích dẫn
        answer, verified_citations = answer_from_evidence(
            question=effective_query,
            citations=top_citations[:limit],
            settings=effective_settings,
        )

        return answer, verified_citations
