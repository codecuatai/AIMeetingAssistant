"""Kiểm thử chuyên sâu cho toàn bộ pipeline RAG Pro."""

import pytest
from core.config import Settings
from modules.rag.query_rewriter import rewrite_conversational_query
from modules.rag.reranker import SemanticReRanker
from modules.rag.router import GREETING_RESPONSE, is_greeting_or_chitchat
from modules.rag.service import RagService


def test_intent_router_recognizes_greetings():
    """Nhận diện lời chào hỏi và không để lọt vào luồng tìm kiếm transcript."""
    assert is_greeting_or_chitchat("hi") is True
    assert is_greeting_or_chitchat("Hi!") is True
    assert is_greeting_or_chitchat("hello") is True
    assert is_greeting_or_chitchat("Xin chào bot") is True
    assert is_greeting_or_chitchat("Chào bạn nhé") is True
    assert is_greeting_or_chitchat("bạn là ai?") is True
    assert is_greeting_or_chitchat("bạn có thể giúp gì?") is True

    # Câu hỏi liên quan nội dung cuộc họp phải trả về False
    assert is_greeting_or_chitchat("Cuộc họp bàn về vấn đề gì?") is False
    assert is_greeting_or_chitchat("Ai phụ trách cập nhật API?") is False
    assert is_greeting_or_chitchat("Có khó khăn gì trong sprint này không?") is False


def test_query_rewriter_resolves_pronouns():
    """Bổ sung ngữ cảnh lịch sử chat cho các câu hỏi phụ thuộc."""
    # Khi không có lịch sử
    assert rewrite_conversational_query("Lan làm gì?", None) == "Lan làm gì?"
    assert rewrite_conversational_query("Lan làm gì?", []) == "Lan làm gì?"

    # Khi có câu hỏi trước nhắc đến deadline API
    history = [
        {"role": "user", "content": "Ai phụ trách API backend?"},
        {"role": "assistant", "content": "Lan sẽ phụ trách cập nhật API backend trước thứ Sáu."},
    ]
    rewritten = rewrite_conversational_query("Thế còn deadline thì sao?", history)
    assert "Ai phụ trách API backend?" in rewritten
    assert "Thế còn deadline thì sao?" in rewritten


def test_semantic_reranker_prioritizes_relevance():
    """ReRanker xếp hạng đoạn có cả từ khóa và ngữ nghĩa cao lên đầu."""
    reranker = SemanticReRanker(top_k=2)
    candidates = [
        {"sourceId": "s1", "text": "Hôm nay thời tiết đẹp quá.", "vector_score": 0.2, "startTime": 0, "endTime": 2},
        {"sourceId": "s2", "text": "Lan sẽ phụ trách API trước thứ Sáu.", "vector_score": 0.85, "startTime": 2, "endTime": 5},
        {"sourceId": "s3", "text": "Minh chốt giữ nguyên PostgreSQL.", "vector_score": 0.5, "startTime": 5, "endTime": 8},
    ]
    ranked = reranker.rerank(query="Lan phụ trách API khi nào?", candidates=candidates)
    assert len(ranked) == 2
    assert ranked[0]["sourceId"] == "s2"
    assert ranked[0]["rerank_score"] > ranked[1]["rerank_score"]


@pytest.mark.asyncio
async def test_rag_service_answers_greeting_without_llm():
    """Khi người dùng nhắn 'hi', RagService trả lời chào mừng ngay lập tức mà không báo lỗi bằng chứng."""
    settings = Settings(app_env="local", ai_mode="local")
    service = RagService(settings=settings)

    answer, citations = await service.answer(
        meeting_id="meet-1",
        question="hi",
        utterances=[{"sourceId": "s1", "text": "Bản ghi bất kỳ", "speakerName": "A", "startTime": 0, "endTime": 1}],
    )
    assert answer == GREETING_RESPONSE
    assert citations == []


@pytest.mark.asyncio
async def test_rag_service_handles_empty_transcript():
    """Khi transcript chưa có lời thoại nào, trả thông báo rõ ràng."""
    settings = Settings(app_env="local", ai_mode="local")
    service = RagService(settings=settings)

    answer, citations = await service.answer(
        meeting_id="meet-empty",
        question="Nội dung cuộc họp là gì?",
        utterances=[],
    )
    assert "Chưa có dữ liệu bản ghi" in answer
    assert citations == []


@pytest.mark.asyncio
async def test_rag_service_hybrid_local_answer():
    """Kiểm tra trọn gói flow RAG Pro ở chế độ local."""
    settings = Settings(app_env="local", ai_mode="local", llm_provider="heuristic")
    service = RagService(settings=settings)

    utterances = [
        {"sourceId": "s1", "speakerName": "Lan", "text": "Tôi sẽ hoàn thành API vào thứ Sáu.", "startTime": 0.0, "endTime": 3.0},
        {"sourceId": "s2", "speakerName": "Minh", "text": "Tôi sẽ kiểm tra cơ sở dữ liệu PostgreSQL.", "startTime": 3.0, "endTime": 6.0},
    ]
    answer, citations = await service.answer(
        meeting_id="meet-test",
        question="Ai hoàn thành API?",
        utterances=utterances,
    )
    assert len(citations) >= 1
    assert citations[0]["sourceId"] == "s1"
    assert "API" in answer
