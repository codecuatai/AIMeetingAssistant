"""Kiểm thử các Embedding Provider trong ai-runtime."""

import pytest
from ai_runtime.embeddings import (
    GeminiEmbeddingProvider,
    HashingEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
    build_embedding_provider,
)


def test_hashing_embedding_provider_shape():
    provider = HashingEmbeddingProvider(dimension=128)
    assert provider.dimension == 128
    vectors = provider.embed(["Hôm nay bàn về kiến trúc RAG", "Kinh phí dự án"])
    assert len(vectors) == 2
    assert len(vectors[0]) == 128
    assert len(vectors[1]) == 128
    # Test deterministic
    vectors_again = provider.embed(["Hôm nay bàn về kiến trúc RAG"])
    assert vectors[0] == vectors_again[0]


def test_hashing_embedding_invalid_dimension():
    with pytest.raises(ValueError):
        HashingEmbeddingProvider(dimension=0)


def test_factory_builds_hashing_by_default():
    provider = build_embedding_provider("unknown_provider", dimension=256)
    assert isinstance(provider, HashingEmbeddingProvider)
    assert provider.dimension == 256


def test_factory_builds_gemini():
    provider = build_embedding_provider("gemini", dimension=768, gemini_api_keys=("test_key",))
    assert isinstance(provider, GeminiEmbeddingProvider)
    assert provider.dimension == 768


def test_factory_builds_openai_compatible():
    provider = build_embedding_provider("ollama", dimension=1024, base_url="http://localhost:11434/v1", model="bge-m3")
    assert isinstance(provider, OpenAICompatibleEmbeddingProvider)
    assert provider.dimension == 1024
    assert provider.model == "bge-m3"
