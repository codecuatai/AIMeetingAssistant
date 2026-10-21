"""Gán nhãn người nói theo thời gian; gán người nói cho đoạn ASR theo thời gian chồng lấp."""

from collections.abc import Iterable

from .models import AlignedSegment, SpeakerTurn, overlap_seconds


def majority_overlap_alignment(
    segments: Iterable[AlignedSegment], turns: Iterable[SpeakerTurn]
) -> list[AlignedSegment]:
    """Chọn nhãn speaker có thời gian chồng lấp lớn nhất với mỗi đoạn ASR."""
    turn_rows = list(turns)
    aligned: list[AlignedSegment] = []
    for segment in segments:
        candidates = [
            (overlap_seconds(segment.start_time, segment.end_time, turn.start_time, turn.end_time), turn.speaker_label)
            for turn in turn_rows
            if overlap_seconds(segment.start_time, segment.end_time, turn.start_time, turn.end_time) > 0
        ]
        speaker = max(candidates, default=(0.0, None))[1]
        aligned.append(AlignedSegment(segment.source_id, segment.start_time, segment.end_time, speaker))
    return aligned
