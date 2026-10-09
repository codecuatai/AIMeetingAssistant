from worker.core.config import WorkerSettings

from .hashing import HashingEmbeddingProvider


def build_embedding_provider(settings: WorkerSettings):
    return HashingEmbeddingProvider(settings.embedding_dimension)
