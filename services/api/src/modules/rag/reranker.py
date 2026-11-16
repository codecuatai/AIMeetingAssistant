"""Lớp chấm điểm và xếp hạng lại (Cross-Encoder / Semantic Re-Ranker)."""

from __future__ import annotations

from typing import Any


class SemanticReRanker:
    """Chấm điểm tương tác câu hỏi - đoạn văn bản để lọc ra các đoạn chuẩn xác nhất."""

    def __init__(self, top_k: int = 5) -> None:
        self.top_k = top_k

    def rerank(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        query_vector: list[float] | None = None,
    ) -> list[dict[str, Any]]:
        """Chấm điểm lại các ứng viên và sắp xếp theo độ phù hợp giảm dần."""
        if not candidates:
            return []

        query_terms = {t.casefold() for t in query.split() if len(t) >= 2}
        scored: list[dict[str, Any]] = []

        for item in candidates:
            text = str(item.get("text") or item.get("chunk_text") or "")
            text_lower = text.casefold()

            # 1. Điểm khớp từ khóa (lexical term coverage)
            matched_terms = sum(1 for term in query_terms if term in text_lower)
            lexical_score = matched_terms / max(len(query_terms), 1)

            # 2. Điểm vector similarity nếu có
            vector_score = float(item.get("vector_score") or item.get("score") or 0.0)

            # 3. Điểm kết hợp chuẩn hóa
            combined_score = 0.55 * vector_score + 0.45 * lexical_score

            # Ưu tiên nhẹ các đoạn có định danh người nói
            if item.get("speaker_name") or item.get("speakerLabel"):
                combined_score += 0.05

            final_score = min(1.0, round(combined_score, 4))
            scored.append({
                **item,
                "score": final_score,
                "rerank_score": final_score,
            })

        # Sắp xếp giảm dần theo điểm số
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[: self.top_k]
