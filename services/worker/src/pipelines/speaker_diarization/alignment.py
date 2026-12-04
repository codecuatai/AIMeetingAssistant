"""Gán nhãn người nói theo thời gian; gán người nói cho đoạn ASR theo thời gian chồng lấp."""

from collections.abc import Iterable
import re
from typing import Any

from .models import AlignedSegment, SpeakerTurn, overlap_seconds

FILLER_WORDS_PATTERN = re.compile(
    r"^(dạ|vâng|ờ|ừ|ừm|uh|um|đúng|đúng rồi|dạ vâng|dạ vâng ạ|vâng ạ|dạ đúng|dạ đúng rồi|ok|oke|okay|rồi|dạ rồi)[.,!?;:…\s]*$",
    re.IGNORECASE,
)


def _join_word_tokens(words: Iterable[dict[str, Any]]) -> str:
    """Nối danh sách word tokens từ cả Whisper (có khoảng trắng đầu) lẫn Gemini (đã strip)."""
    parts = [str(word.get("text", "")) for word in words if str(word.get("text", "")).strip()]
    if not parts:
        return ""
    if any(part[:1].isspace() for part in parts[1:]):
        joined = "".join(parts)
    else:
        joined = " ".join(part.strip() for part in parts)
    return re.sub(r"\s+([,.!?;:…])", r"\1", " ".join(joined.split()))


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

        groups = _smooth_word_groups(groups)

        for index, (speaker, group_words) in enumerate(groups, start=1):
            text = _join_word_tokens(group_words)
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
    result = smooth_micro_turns(result)
    # Public API evidence IDs must be sequential s1, s2, ...; the original ASR
    # source ID remains available as internal provenance after a split.
    for index, segment in enumerate(result, start=1):
        segment["sourceId"] = f"s{index}"
    return result


def _smooth_word_groups(
    groups: list[tuple[str, list[dict[str, Any]]]],
    *,
    max_duration: float = 1.2,
    max_gap: float = 0.6,
) -> list[tuple[str, list[dict[str, Any]]]]:
    """Gộp các từ đệm cực ngắn vào cùng nhóm speaker của câu nói xung quanh."""
    if len(groups) < 3:
        return groups
    i = 1
    while i < len(groups) - 1:
        prev_speaker, prev_words = groups[i - 1]
        curr_speaker, curr_words = groups[i]
        next_speaker, next_words = groups[i + 1]
        if prev_speaker == next_speaker and prev_speaker not in (None, "SPEAKER_UNKNOWN"):
            curr_text = _join_word_tokens(curr_words)
            curr_duration = max(w["endTime"] for w in curr_words) - min(w["startTime"] for w in curr_words)
            gap_prev = min(w["startTime"] for w in curr_words) - max(w["endTime"] for w in prev_words)
            gap_next = min(w["startTime"] for w in next_words) - max(w["endTime"] for w in curr_words)
            if (
                0 <= curr_duration <= max_duration
                and gap_prev <= max_gap
                and gap_next <= max_gap
                and FILLER_WORDS_PATTERN.match(curr_text.strip())
            ):
                merged_words = prev_words + curr_words + next_words
                groups[i - 1] = (prev_speaker, merged_words)
                del groups[i:i + 2]
                i = max(1, i - 1)
                continue
        i += 1
    return groups


def smooth_micro_turns(
    rows: list[dict[str, Any]],
    *,
    max_duration: float = 1.2,
    max_gap: float = 0.6,
) -> list[dict[str, Any]]:
    """
    Nối các lượt phát ngôn đệm cực ngắn (< 1.2s, chứa từ như 'Dạ', 'Vâng', 'Ờ', 'Đúng')
    nằm sát giữa hai phát ngôn của cùng speaker chính (khoảng cách <= 0.6s),
    tránh tách thành hàng biệt lập mà giữ liên tục theo dòng chảy hội thoại.
    """
    if len(rows) < 3:
        return [dict(row) for row in rows]

    smoothed: list[dict[str, Any]] = [dict(row) for row in rows]
    i = 1
    while i < len(smoothed) - 1:
        prev = smoothed[i - 1]
        curr = smoothed[i]
        following = smoothed[i + 1]

        prev_speaker = prev.get("speakerLabel")
        following_speaker = following.get("speakerLabel")

        if (
            prev_speaker
            and prev_speaker == following_speaker
            and prev_speaker not in (None, "SPEAKER_UNKNOWN")
        ):
            curr_text = str(curr.get("text", "")).strip()
            curr_duration = float(curr.get("endTime", 0)) - float(curr.get("startTime", 0))
            gap_prev = float(curr.get("startTime", 0)) - float(prev.get("endTime", 0))
            gap_next = float(following.get("startTime", 0)) - float(curr.get("endTime", 0))

            if (
                0 <= curr_duration <= max_duration
                and gap_prev <= max_gap
                and gap_next <= max_gap
                and FILLER_WORDS_PATTERN.match(curr_text)
            ):
                combined_text = f"{prev.get('text', '')} {curr_text} {following.get('text', '')}".strip()
                prev["text"] = combined_text
                prev["endTime"] = following["endTime"]
                if "words" in prev and "words" in following:
                    prev["words"] = [
                        *prev.get("words", []),
                        *curr.get("words", []),
                        *following.get("words", []),
                    ]
                del smoothed[i:i + 2]
                i = max(1, i - 1)
                continue
        i += 1
    return smoothed


def fill_short_unknown_gaps(
    rows: list[dict[str, Any]], *, max_duration: float = 0.25, max_gap: float = 0.5
) -> list[dict[str, Any]]:
    """Bridge only sub-word timestamp glitches, never a spoken interjection."""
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
