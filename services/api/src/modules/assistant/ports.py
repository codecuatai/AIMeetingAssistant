from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    source_ids: tuple[str, ...]
    text: str
    score: float


class MeetingRetriever(Protocol):
    async def retrieve(self, meeting_id: str, question: str, *, limit: int = 8) -> Sequence[RetrievedChunk]: ...


class CitedAnswerGenerator(Protocol):
    async def answer(self, question: str, context: Sequence[RetrievedChunk]) -> AsyncIterator[str]: ...
