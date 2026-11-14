"""Provider embedding băm xác định, dùng làm fallback hoặc trong môi trường test/offline nhẹ."""

from __future__ import annotations

import hashlib
import math


class HashingEmbeddingProvider:
    """Deterministic embedding fallback with cosine-friendly unit vectors."""

    def __init__(self, dimension: int = 1536) -> None:
        if dimension <= 0:
            raise ValueError("embedding dimension must be positive")
        self._dimension = dimension

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Chuyển văn bản thành vector đơn vị xác định."""
        result: list[list[float]] = []
        for text in texts:
            vector = [0.0] * self._dimension
            tokens = text.casefold().split() or [""]
            for token in tokens:
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                index = int.from_bytes(digest[:4], "big") % self._dimension
                sign = 1.0 if digest[4] % 2 else -1.0
                vector[index] += sign
            norm = math.sqrt(sum(value * value for value in vector)) or 1.0
            result.append([value / norm for value in vector])
        return result
