"""Tạo đoạn và chỉ mục tìm kiếm cuộc họp: chunker."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TranscriptChunk:
    """Biểu diễn bản chép lời đoạn dữ liệu và các trường dữ liệu liên quan."""
    chunk_id: str
    meeting_id: str
    source_ids: tuple[str, ...]
    text: str


def chunk_transcript(meeting_id: str, rows: list[tuple[str, str]], max_chars: int = 1200) -> list[TranscriptChunk]:
    """Chia transcript thành các phần giới hạn độ dài và giữ source ID."""
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    chunks: list[TranscriptChunk] = []
    current_ids: list[str] = []
    current_text = ""
    chunk_number = 1
    for source_id, text in rows:
        candidate = f"{current_text} {text}".strip()
        if current_text and len(candidate) > max_chars:
            chunks.append(TranscriptChunk(f"{meeting_id}:chunk:{chunk_number}", meeting_id, tuple(current_ids), current_text))
            chunk_number += 1
            current_ids, current_text = [], ""
        current_ids.append(source_id)
        current_text = f"{current_text} {text}".strip()
    if current_text:
        chunks.append(TranscriptChunk(f"{meeting_id}:chunk:{chunk_number}", meeting_id, tuple(current_ids), current_text))
    return chunks
