from collections.abc import Sequence
from typing import Protocol

from .models import RetrievedChunk


class Retriever(Protocol):
    async def retrieve(self, meeting_id: str, question: str, limit: int = 8) -> Sequence[RetrievedChunk]: ...
