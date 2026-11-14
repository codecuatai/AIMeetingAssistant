"""Bộ truy xuất lai Hybrid Retriever (Dense Vector + Full-Text Search + RRF)."""

from __future__ import annotations

import math
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from ai_runtime.embeddings import EmbeddingProvider

from .chunker import SpeakerAwareChunker


def _cosine_similarity(vec1: list[float], vec2: list[float]) -> float:
    """Tính độ tương đồng cosine giữa 2 vector float."""
    dot = sum(a * b for a, b in zip(vec1, vec2, strict=False))
    norm1 = math.sqrt(sum(a * a for a in vec1)) or 1.0
    norm2 = math.sqrt(sum(b * b for b in vec2)) or 1.0
    return dot / (norm1 * norm2)


class HybridRetriever:
    """Truy xuất lai kết hợp Dense pgvector và Sparse Full-Text search."""

    def __init__(
        self,
        embedder: EmbeddingProvider,
        engine: AsyncEngine | None = None,
        chunker: SpeakerAwareChunker | None = None,
    ) -> None:
        self.embedder = embedder
        self.engine = engine
        self.chunker = chunker or SpeakerAwareChunker()

    async def retrieve(
        self,
        meeting_id: str,
        query: str,
        utterances: list[dict[str, Any]],
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Truy xuất danh sách đoạn bằng chứng ứng viên cho câu hỏi."""
        if not query.strip():
            return []

        # 1. Tạo vector biểu diễn ngữ nghĩa cho câu hỏi
        try:
            query_vectors = self.embedder.embed([query])
            query_vector = query_vectors[0] if query_vectors else []
        except Exception:
            query_vector = []

        candidates: list[dict[str, Any]] = []

        # 2. Thử truy xuất từ database PostgreSQL (nếu có engine)
        if self.engine is not None:
            try:
                candidates = await self._retrieve_from_db(meeting_id, query, query_vector, limit)
            except Exception:
                candidates = []

        # 3. Nếu DB chưa có chunk cho meeting này hoặc dùng in-memory adapter, fallback sang in-memory chunks
        if not candidates and utterances:
            candidates = self._retrieve_from_utterances(meeting_id, query, query_vector, utterances, limit)

        return candidates

    async def _retrieve_from_db(
        self,
        meeting_id: str,
        query: str,
        query_vector: list[float],
        limit: int,
    ) -> list[dict[str, Any]]:
        """Truy xuất song song Dense Vector và Sparse Search từ PostgreSQL và hợp nhất qua RRF."""
        mid = UUID(meeting_id)
        dense_rows = []

        async with self.engine.connect() as conn:
            # A. Dense Vector Search qua pgvector HNSW (nếu có vector)
            if query_vector:
                vector_literal = "[" + ",".join(str(float(v)) for v in query_vector) + "]"
                dense_stmt = text(
                    "SELECT source_id, chunk_text, speaker_name, start_time, end_time, "
                    "       1 - (embedding <=> :vec::vector) AS v_score "
                    "FROM transcript_chunks "
                    "WHERE meeting_id = :mid AND embedding IS NOT NULL "
                    "ORDER BY embedding <=> :vec::vector LIMIT :lim"
                )
                dense_rows = (await conn.execute(dense_stmt, {"mid": mid, "vec": vector_literal, "lim": limit})).mappings().all()

            # B. Sparse Full-Text Search qua tsvector / GIN
            sparse_stmt = text(
                "SELECT source_id, chunk_text, speaker_name, start_time, end_time, "
                "       ts_rank_cd(tsv, plainto_tsquery('simple', :q)) AS s_score "
                "FROM transcript_chunks "
                "WHERE meeting_id = :mid AND tsv @@ plainto_tsquery('simple', :q) "
                "ORDER BY s_score DESC LIMIT :lim"
            )
            sparse_rows = (await conn.execute(sparse_stmt, {"mid": mid, "q": query, "lim": limit})).mappings().all()

        # C. Reciprocal Rank Fusion (RRF)
        rrf_scores: dict[str, float] = {}
        row_map: dict[str, dict[str, Any]] = {}
        k = 60.0

        for rank, row in enumerate(dense_rows, 1):
            sid = str(row["source_id"])
            rrf_scores[sid] = rrf_scores.get(sid, 0.0) + (1.0 / (k + rank))
            row_map[sid] = {
                "sourceId": row["source_id"].split(",")[0] if row["source_id"] else "s1",
                "sourceIds": row["source_id"].split(",") if row["source_id"] else [],
                "text": row["chunk_text"],
                "speaker_name": row["speaker_name"],
                "startTime": float(row["start_time"] or 0.0),
                "endTime": float(row["end_time"] or 0.0),
                "vector_score": float(row["v_score"] or 0.0),
            }

        for rank, row in enumerate(sparse_rows, 1):
            sid = str(row["source_id"])
            rrf_scores[sid] = rrf_scores.get(sid, 0.0) + (1.0 / (k + rank))
            if sid not in row_map:
                row_map[sid] = {
                    "sourceId": row["source_id"].split(",")[0] if row["source_id"] else "s1",
                    "sourceIds": row["source_id"].split(",") if row["source_id"] else [],
                    "text": row["chunk_text"],
                    "speaker_name": row["speaker_name"],
                    "startTime": float(row["start_time"] or 0.0),
                    "endTime": float(row["end_time"] or 0.0),
                    "vector_score": 0.5,
                }

        merged: list[dict[str, Any]] = []
        for sid, score in sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True):
            item = row_map[sid]
            merged.append({**item, "score": score})

        return merged[:limit]

    def _retrieve_from_utterances(
        self,
        meeting_id: str,
        query: str,
        query_vector: list[float],
        utterances: list[dict[str, Any]],
        limit: int,
    ) -> list[dict[str, Any]]:
        """Phân mảnh và tính độ tương đồng cosine + lexical trên bộ nhớ."""
        chunks = self.chunker.chunk(meeting_id, utterances)
        if not chunks:
            return []

        chunk_texts = [c.text for c in chunks]
        chunk_vectors = self.embedder.embed(chunk_texts) if query_vector else []
        query_terms = {t.casefold() for t in query.split() if len(t) >= 2}

        scored: list[dict[str, Any]] = []
        for idx, chunk in enumerate(chunks):
            v_score = _cosine_similarity(query_vector, chunk_vectors[idx]) if idx < len(chunk_vectors) else 0.5
            text_lower = chunk.text.casefold()
            lexical_hits = sum(1 for term in query_terms if term in text_lower)
            l_score = lexical_hits / max(len(query_terms), 1)

            final_score = 0.6 * v_score + 0.4 * l_score
            scored.append({
                "sourceId": chunk.source_ids[0] if chunk.source_ids else "s1",
                "sourceIds": list(chunk.source_ids),
                "text": chunk.text,
                "speaker_name": chunk.speaker_name,
                "startTime": chunk.start_time,
                "endTime": chunk.end_time,
                "vector_score": v_score,
                "score": final_score,
            })

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:limit]
