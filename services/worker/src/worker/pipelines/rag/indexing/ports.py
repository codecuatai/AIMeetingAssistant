from typing import Protocol

from .chunker import TranscriptChunk


class EmbeddingIndexer(Protocol):
    def index(self, chunks: list[TranscriptChunk]) -> int: ...
