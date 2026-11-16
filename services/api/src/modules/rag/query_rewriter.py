"""Làm rõ câu hỏi hội thoại nhiều lượt (Multi-turn Contextual Query Rewriting).

Chuyển các câu hỏi tiếp nối ("Thế việc đó ai làm?", "Thời hạn là bao giờ?")
thành câu hỏi độc lập đầy đủ thực thể để tìm kiếm RAG chính xác.
"""

from __future__ import annotations

import re


def rewrite_conversational_query(
    question: str,
    chat_history: list[dict[str, str]] | None = None,
) -> str:
    """Viết lại câu hỏi dựa trên lịch sử hội thoại gần nhất nếu có đại từ thay thế."""
    trimmed = question.strip()
    if not chat_history or len(chat_history) < 2:
        return trimmed

    # Nhận diện các đại từ chỉ định thay thế thường gặp trong tiếng Việt
    context_signals = [
        r"\b(việc đó|cái đó|vấn đề đó|nó|ông ấy|bà ấy|anh ấy|chị ấy|bạn ấy|người đó)\b",
        r"\b(thế còn|còn ai|thời hạn là|bao giờ xong|khi nào xong)\b",
    ]
    needs_context = any(re.search(pat, trimmed, re.IGNORECASE) for pat in context_signals)
    if not needs_context:
        return trimmed

    # Lấy tin nhắn người dùng và trợ lý gần nhất để bổ sung ngữ cảnh thực thể
    last_user_msg = ""
    for msg in reversed(chat_history):
        if msg.get("role") == "user" and msg.get("content") != trimmed:
            last_user_msg = msg.get("content", "").strip()
            break

    if last_user_msg:
        # Bổ sung thực thể từ câu trước vào câu hiện tại để retriever tìm trúng
        return f"{trimmed} (liên quan đến: {last_user_msg})"

    return trimmed
