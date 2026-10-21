"""Hợp đồng dữ liệu cho bước trích xuất thông minh; tạo định danh nguồn ổn định cho bản chép lời."""

from collections.abc import Iterable


def serialize_transcript_for_llm(rows: Iterable[tuple[str, str, float, float]]) -> str:
    """Serialize transcript with compact source aliases and no trusted timestamps."""

    return "\n".join(f"[{source_id}] {text}" for source_id, text, _, _ in rows)
