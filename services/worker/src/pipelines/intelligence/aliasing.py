"""Hợp đồng dữ liệu cho bước trích xuất thông minh; tạo định danh nguồn ổn định cho bản chép lời."""

from collections.abc import Iterable


def serialize_transcript_for_llm(rows: Iterable[tuple]) -> str:
    """Serialize transcript with compact source aliases and no trusted timestamps."""
    lines = []
    for row in rows:
        source_id, text = row[:2]
        speaker = str(row[4]) if len(row) > 4 and row[4] else ""
        speaker_hint = f" <speaker:{speaker}>" if speaker and speaker != "SPEAKER_UNKNOWN" else ""
        lines.append(f"[{source_id}]{speaker_hint} {' '.join(str(text).split())}")
    return "\n".join(lines)
