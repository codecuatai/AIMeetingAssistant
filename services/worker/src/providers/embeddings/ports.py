"""Adapter tạo vector biểu diễn; định nghĩa giao diện giữa nghiệp vụ và adapter."""

from typing import Protocol


class EmbeddingProvider(Protocol):
    """Định nghĩa giao diện cho vector biểu diễn nhà cung cấp để thay thế adapter mà không đổi nghiệp vụ."""
    # Chuyển văn bản thành vector để lập chỉ mục hoặc truy xuất.
    def embed(self, texts: list[str]) -> list[list[float]]: ...
