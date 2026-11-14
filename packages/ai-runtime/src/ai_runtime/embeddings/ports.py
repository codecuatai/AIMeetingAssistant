"""Giao thức chuẩn cho các provider chuyển văn bản thành vector embedding."""

from __future__ import annotations

from typing import Protocol


class EmbeddingProvider(Protocol):
    """Định nghĩa giao diện cho vector embedding provider."""

    @property
    def dimension(self) -> int: ...

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Chuyển đổi danh sách văn bản thành danh sách vector float."""
        ...
