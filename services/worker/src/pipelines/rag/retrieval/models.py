"""Truy xuất nội dung cuộc họp; định nghĩa kiểu dữ liệu và ràng buộc của miền."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    """Biểu diễn retrieved đoạn dữ liệu và các trường dữ liệu liên quan."""
    source_ids: tuple[str, ...]
    text: str
    score: float
