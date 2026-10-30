"""Lọc kết quả nhận dạng giọng nói; loại đoạn ASR lặp, bất thường hoặc không có nội dung."""

import re
import math
from collections.abc import Iterable

from ..models import TranscriptSegment

HALLUCINATION_SIGNATURES = ("hãy đăng ký kênh", "subtitles by", "cảm ơn đã xem video")


def normalize_meeting_terms(text: str, glossary: dict[str, str] | None = None) -> str:
    """Chuẩn hóa cuộc họp terms về định dạng dùng chung của pipeline."""
    normalized = " ".join(text.split())
    for source, target in (glossary or {}).items():
        normalized = re.sub(re.escape(source), target, normalized, flags=re.IGNORECASE)
    return normalized


def is_repetitive(text: str) -> bool:
    """Xác định liệu repetitive có thỏa điều kiện hay không."""
    words = text.casefold().split()
    return len(words) >= 6 and len(set(words)) <= max(2, len(words) // 4)


def is_implausibly_fast(text: str, duration_seconds: float) -> bool:
    """Xác định liệu implausibly fast có thỏa điều kiện hay không."""
    if not math.isfinite(duration_seconds) or duration_seconds <= 0:
        return True
    # Word timestamps may round a short interjection down to less than a second.
    # Use a one-second floor so five valid Vietnamese syllables in 0.8s survive,
    # while long bursts and invalid/non-positive timestamps remain rejected.
    effective_duration = max(1.0, duration_seconds)
    return len(text.split()) / effective_duration > 6.0 or len(text) / effective_duration > 32.0


def is_hallucination_signature(text: str) -> bool:
    """Xác định liệu hallucination signature có thỏa điều kiện hay không."""
    lowered = text.casefold()
    return any(signature in lowered for signature in HALLUCINATION_SIGNATURES)


def deduplicate(segments: Iterable[TranscriptSegment]) -> list[TranscriptSegment]:
    """Bỏ các đoạn ASR trùng thời gian và nội dung."""
    result: list[TranscriptSegment] = []
    seen: set[tuple[float, float, str]] = set()
    for segment in segments:
        key = (segment.start_time, segment.end_time, segment.text.casefold().strip())
        if key not in seen:
            result.append(segment)
            seen.add(key)
    return result


def apply_filters(segments: Iterable[TranscriptSegment], glossary: dict[str, str] | None = None,
                  *, audit: list[dict] | None = None) -> list[TranscriptSegment]:
    """Chuẩn hóa thuật ngữ và bỏ các đoạn ASR lặp hoặc bất thường."""
    cleaned: list[TranscriptSegment] = []
    for segment in segments:
        text = normalize_meeting_terms(segment.text, glossary)
        duration = segment.end_time - segment.start_time
        reason = None
        if not text:
            reason = "empty_text"
        elif not math.isfinite(segment.start_time) or not math.isfinite(segment.end_time) or duration <= 0:
            reason = "invalid_timing"
        # Do not erase a whole turn just because it contains a signature phrase.
        elif not segment.words and text.casefold().strip(" .!?,;:") in HALLUCINATION_SIGNATURES:
            reason = "exact_hallucination_signature"
        if audit is not None and (reason or is_implausibly_fast(text, duration) or is_repetitive(text)):
            audit.append({"sourceId": segment.source_id, "action": "drop" if reason else "keep",
                          "reason": reason or "unusual_speech_rate_or_repetition"})
        if reason:
            continue
        cleaned.append(TranscriptSegment(segment.source_id, segment.start_time, segment.end_time, text, segment.confidence, segment.is_retracted, segment.words))
    return deduplicate(cleaned)
