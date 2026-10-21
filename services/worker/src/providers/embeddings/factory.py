"""Adapter tạo vector biểu diễn; chọn adapter theo cấu hình runtime."""

from core.config import WorkerSettings

from .hashing import HashingEmbeddingProvider


def build_embedding_provider(settings: WorkerSettings):
    """Tạo vector biểu diễn nhà cung cấp từ dữ liệu đầu vào."""
    return HashingEmbeddingProvider(settings.embedding_dimension)
