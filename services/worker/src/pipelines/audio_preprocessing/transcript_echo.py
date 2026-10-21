"""Tiền xử lý tín hiệu âm thanh: bản chép lời tiếng vọng."""

from difflib import SequenceMatcher


def is_duplicate_transcript(candidate: str, recent_system_text: str, threshold: float = 0.60) -> bool:
    """Xác định liệu duplicate bản chép lời có thỏa điều kiện hay không."""
    left = " ".join(candidate.casefold().split())
    right = " ".join(recent_system_text.casefold().split())
    if not left or not right:
        return False
    return SequenceMatcher(None, left, right).ratio() >= threshold
