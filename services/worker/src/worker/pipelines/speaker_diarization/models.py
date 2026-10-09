from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SpeakerTurn:
    speaker_label: str
    start_time: float
    end_time: float


@dataclass(frozen=True, slots=True)
class AlignedSegment:
    source_id: str
    start_time: float
    end_time: float
    speaker_label: str | None


def overlap_seconds(left_start: float, left_end: float, right_start: float, right_end: float) -> float:
    return max(0.0, min(left_end, right_end) - max(left_start, right_start))
