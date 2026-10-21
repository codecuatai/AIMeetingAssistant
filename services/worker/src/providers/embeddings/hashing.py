"""Adapter tạo vector biểu diễn; tạo vector xác định từ văn bản."""

from __future__ import annotations

import hashlib
import math


class HashingEmbeddingProvider:
    """Deterministic embedding fallback with cosine-friendly unit vectors."""

    def __init__(self, dimension: int = 1536) -> None:
        """Lưu cấu hình provider và kho media dùng cho các lần xử lý sau."""
        if dimension <= 0:
            raise ValueError("embedding dimension must be positive")
        self.dimension = dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Chuyển văn bản thành vector để lập chỉ mục hoặc truy xuất."""
        result: list[list[float]] = []
        for text in texts:
            vector = [0.0] * self.dimension
            tokens = text.casefold().split() or [""]
            for token in tokens:
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                index = int.from_bytes(digest[:4], "big") % self.dimension
                sign = 1.0 if digest[4] % 2 else -1.0
                vector[index] += sign
            norm = math.sqrt(sum(value * value for value in vector)) or 1.0
            result.append([value / norm for value in vector])
        return result
