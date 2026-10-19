from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TranscriptSegment:
    source_id: str
    start_time: float
    end_time: float
    text: str
    confidence: float | None = None
    is_retracted: bool = False
