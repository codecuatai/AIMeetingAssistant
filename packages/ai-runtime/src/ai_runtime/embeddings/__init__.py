"""Module quản lý vector embedding cho hệ thống RAG."""

from .factory import build_embedding_provider
from .gemini import GeminiEmbeddingProvider
from .hashing import HashingEmbeddingProvider
from .openai_compatible import OpenAICompatibleEmbeddingProvider
from .ports import EmbeddingProvider

__all__ = [
    "EmbeddingProvider",
    "HashingEmbeddingProvider",
    "GeminiEmbeddingProvider",
    "OpenAICompatibleEmbeddingProvider",
    "build_embedding_provider",
]
