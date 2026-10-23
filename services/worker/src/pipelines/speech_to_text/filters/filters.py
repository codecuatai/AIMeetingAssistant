"""Lọc kết quả nhận dạng giọng nói; loại đoạn ASR lặp, bất thường hoặc không có nội dung."""

import re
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
    if duration_seconds <= 0:
        return True
    return len(text.split()) / duration_seconds > 6.0 or len(text) / duration_seconds > 32.0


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


def apply_filters(segments: Iterable[TranscriptSegment], glossary: dict[str, str] | None = None) -> list[TranscriptSegment]:
    """Chuẩn hóa thuật ngữ và bỏ các đoạn ASR lặp hoặc bất thường."""
    cleaned: list[TranscriptSegment] = []
    for segment in segments:
        text = normalize_meeting_terms(segment.text, glossary)
        if not text or is_repetitive(text) or is_implausibly_fast(text, segment.end_time - segment.start_time) or is_hallucination_signature(text):
            continue
        cleaned.append(TranscriptSegment(segment.source_id, segment.start_time, segment.end_time, text, segment.confidence, segment.is_retracted, segment.words))
    return deduplicate(cleaned)
