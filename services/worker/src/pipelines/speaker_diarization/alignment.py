"""Gán nhãn người nói theo thời gian; gán người nói cho đoạn ASR theo thời gian chồng lấp."""

from collections.abc import Iterable
from typing import Any

from .models import AlignedSegment, SpeakerTurn, overlap_seconds


def majority_overlap_alignment(
    segments: Iterable[AlignedSegment], turns: Iterable[SpeakerTurn]
) -> list[AlignedSegment]:
    """Sum overlap per speaker and leave ambiguous ASR segments unassigned."""
    turn_rows = list(turns)
    aligned: list[AlignedSegment] = []
    for segment in segments:
        coverage: dict[str, float] = {}
        for turn in turn_rows:
            overlap = overlap_seconds(
                segment.start_time, segment.end_time, turn.start_time, turn.end_time
            )
            coverage[turn.speaker_label] = coverage.get(turn.speaker_label, 0.0) + overlap
        ranked = sorted(coverage.items(), key=lambda row: row[1], reverse=True)
        duration = max(0.0, segment.end_time - segment.start_time)
        speaker = None
        if ranked and duration and ranked[0][1] >= 0.25 * duration:
            if len(ranked) == 1 or ranked[0][1] >= 1.25 * ranked[1][1]:
                speaker = ranked[0][0]
        aligned.append(AlignedSegment(segment.source_id, segment.start_time, segment.end_time, speaker))
    return aligned


def split_transcript_at_speaker_turns(
    transcript_rows: Iterable[dict[str, Any]], turns: Iterable[SpeakerTurn]
) -> list[dict[str, Any]]:
    """Gán speaker cho từng từ rồi chia đoạn ASR tại chỗ đổi người nói."""
    turn_rows = list(turns)
    result: list[dict[str, Any]] = []
    for row in transcript_rows:
        words = [
            word for word in row.get("words", ())
            if word["endTime"] > word["startTime"] and str(word["text"]).strip()
        ]
        base = {key: value for key, value in row.items() if key != "words"}
        base["asrSourceId"] = row["sourceId"]
        if not words:
            aligned = majority_overlap_alignment(
                [AlignedSegment(row["sourceId"], row["startTime"], row["endTime"], None)],
                turn_rows,
            )[0]
            duration = row["endTime"] - row["startTime"]
            competing = {
                turn.speaker_label for turn in turn_rows
                if overlap_seconds(row["startTime"], row["endTime"], turn.start_time, turn.end_time)
                >= max(0.1, 0.1 * duration)
            }
            base["speakerLabel"] = (
                aligned.speaker_label if len(competing) <= 1 and aligned.speaker_label
                else "SPEAKER_UNKNOWN"
            )
            result.append(base)
            continue

        groups: list[tuple[str, list[dict[str, Any]]]] = []
        for word in words:
            speaker = majority_overlap_alignment(
                [AlignedSegment(row["sourceId"], word["startTime"], word["endTime"], None)],
                turn_rows,
            )[0].speaker_label or "SPEAKER_UNKNOWN"
            if (
                groups
                and groups[-1][0] == speaker
                and word["startTime"] - groups[-1][1][-1]["endTime"] <= 3.0
            ):
                groups[-1][1].append(word)
            else:
                groups.append((speaker, [word]))

        for index, (speaker, group_words) in enumerate(groups, start=1):
            text = " ".join("".join(str(word["text"]) for word in group_words).split())
            if not text:
                continue
            result.append(
                {
                    **base,
                    "sourceId": row["sourceId"] if len(groups) == 1 else f'{row["sourceId"]}-p{index}',
                    "startTime": group_words[0]["startTime"],
                    "endTime": max(word["endTime"] for word in group_words),
                    "text": row["text"] if len(groups) == 1 else text,
                    "speakerLabel": speaker,
                }
            )
    result = fill_short_unknown_gaps(result)
    # Public API evidence IDs must be sequential s1, s2, ...; the original ASR
    # source ID remains available as internal provenance after a split.
    for index, segment in enumerate(result, start=1):
        segment["sourceId"] = f"s{index}"
    return result


def fill_short_unknown_gaps(
    rows: list[dict[str, Any]], *, max_duration: float = 2.0, max_gap: float = 0.5
) -> list[dict[str, Any]]:
    """Bridge a short uncertain word only when the same known voice surrounds it."""
    smoothed = [dict(row) for row in rows]
    for index in range(1, len(rows) - 1):
        previous, current, following = rows[index - 1:index + 2]
        speaker = previous.get("speakerLabel")
        if (
            current.get("speakerLabel") == "SPEAKER_UNKNOWN"
            and speaker not in (None, "SPEAKER_UNKNOWN")
            and following.get("speakerLabel") == speaker
            and 0 < current["endTime"] - current["startTime"] <= max_duration
            and current["startTime"] - previous["endTime"] <= max_gap
            and following["startTime"] - current["endTime"] <= max_gap
        ):
            smoothed[index]["speakerLabel"] = speaker
    return smoothed
