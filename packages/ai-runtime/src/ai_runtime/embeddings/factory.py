"""Khởi tạo provider embedding theo cấu hình AI_MODE và biến môi trường."""

from __future__ import annotations

from .gemini import GeminiEmbeddingProvider
from .hashing import HashingEmbeddingProvider
from .openai_compatible import OpenAICompatibleEmbeddingProvider
from .ports import EmbeddingProvider


def build_embedding_provider(
    provider_name: str = "hashing",
    dimension: int = 1536,
    gemini_api_keys: tuple[str, ...] = (),
    base_url: str = "",
    model: str = "",
    api_key: str = "",
    timeout: float = 30.0,
) -> EmbeddingProvider:
    """Chọn và khởi tạo EmbeddingProvider phù hợp."""
    name = (provider_name or "hashing").strip().lower()

    if name in {"gemini", "google"} and gemini_api_keys:
        return GeminiEmbeddingProvider(
            api_keys=gemini_api_keys,
            model=model or "gemini-embedding-001",
            dimension=dimension,
            timeout=timeout,
        )

    if name in {"ollama", "openai", "openai_compatible", "local"}:
        return OpenAICompatibleEmbeddingProvider(
            base_url=base_url or "http://localhost:11434/v1",
            model=model or "bge-m3",
            api_key=api_key or "ollama",
            dimension=dimension,
            timeout=timeout,
        )

    return HashingEmbeddingProvider(dimension=dimension)
