from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    source_ids: tuple[str, ...]
    text: str
    score: float
