"""Một biến AI_MODE chọn cùng cấu hình ASR, diarization và LLM cho hai service."""

from .config import DEFAULT_ENV_FILE, AiConfigurationError, AiProfile, load_environment, load_profile, resolve_profile
from .config import diarization_capabilities
from .embeddings import (
    EmbeddingProvider,
    GeminiEmbeddingProvider,
    HashingEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
    build_embedding_provider,
)
from .keys import ApiKeyPool
from .quota import ApiQuotaError, is_quota_error
from .rag import DialogueChunk, SpeakerAwareChunker

__all__ = [
    "DEFAULT_ENV_FILE", "AiConfigurationError", "AiProfile", "load_environment",
    "load_profile", "resolve_profile", "diarization_capabilities",
    "ApiKeyPool",
    "ApiQuotaError", "is_quota_error",
    "EmbeddingProvider",
    "HashingEmbeddingProvider",
    "GeminiEmbeddingProvider",
    "OpenAICompatibleEmbeddingProvider",
    "build_embedding_provider",
    "DialogueChunk",
    "SpeakerAwareChunker",
]
