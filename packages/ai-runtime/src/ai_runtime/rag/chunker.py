"""Speaker-aware Dialogue Chunker cho cuộc họp.

Gom các lượt nói kế tiếp thành các đoạn hội thoại có ngữ cảnh người nói,
mốc thời gian và danh sách source_id để phục vụ Hybrid RAG.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class DialogueChunk:
    """Đoạn hội thoại đã được phân mảnh kèm metadata ngữ cảnh."""

    chunk_id: str
    meeting_id: str
    source_ids: tuple[str, ...]
    speaker_id: str | None
    speaker_name: str | None
    start_time: float
    end_time: float
    text: str


class SpeakerAwareChunker:
    """Phân mảnh transcript dựa trên lượt hội thoại của người nói."""

    def __init__(
        self,
        max_chars: int = 800,
        min_chars: int = 100,
        overlap_turns: int = 1,
    ) -> None:
        self.max_chars = max_chars
        self.min_chars = min_chars
        self.overlap_turns = overlap_turns

    def chunk(
        self,
        meeting_id: str,
        utterances: list[dict[str, Any]],
    ) -> list[DialogueChunk]:
        """Tạo các chunk hội thoại từ danh sách utterances theo speaker turn."""
        if not utterances:
            return []

        normalized_turns: list[dict[str, Any]] = []
        for row in utterances:
            source_id = str(row.get("sourceId") or row.get("source_id") or "")
            text = str(row.get("text") or "").strip()
            if not text:
                continue
            speaker_id = row.get("speakerId") or row.get("speaker_id")
            speaker_name = (
                row.get("speakerName")
                or row.get("speaker_name")
                or row.get("speakerLabel")
                or row.get("speaker_label")
                or (str(speaker_id) if speaker_id else None)
                or "Chưa rõ"
            )
            start_time = float(row.get("startTime") or row.get("start_time") or 0.0)
            end_time = float(row.get("endTime") or row.get("end_time") or start_time)

            normalized_turns.append({
                "source_id": source_id,
                "text": text,
                "speaker_id": str(speaker_id) if speaker_id else None,
                "speaker_name": str(speaker_name),
                "start_time": start_time,
                "end_time": end_time,
                "formatted": f"{speaker_name}: {text}",
            })

        if not normalized_turns:
            return []

        chunks: list[DialogueChunk] = []
        chunk_idx = 1
        i = 0
        n = len(normalized_turns)

        while i < n:
            current_window: list[dict[str, Any]] = [normalized_turns[i]]
            current_speaker = normalized_turns[i]["speaker_name"]
            current_length = len(normalized_turns[i]["formatted"])
            j = i + 1

            # Gom các turn liên tiếp của cùng người nói cho đến khi đạt max_chars
            while j < n:
                next_turn = normalized_turns[j]
                turn_len = len(next_turn["formatted"])
                if next_turn["speaker_name"] == current_speaker and (current_length + turn_len <= self.max_chars):
                    current_window.append(next_turn)
                    current_length += turn_len + 1
                    j += 1
                else:
                    break

            source_ids = tuple(t["source_id"] for t in current_window if t["source_id"])
            speakers = list(dict.fromkeys(t["speaker_name"] for t in current_window))
            speaker_ids = list(dict.fromkeys(t["speaker_id"] for t in current_window if t["speaker_id"]))
            start_time = current_window[0]["start_time"]
            end_time = current_window[-1]["end_time"]
            combined_text = "\n".join(t["formatted"] for t in current_window)

            chunk = DialogueChunk(
                chunk_id=f"{meeting_id}:chunk:{chunk_idx}",
                meeting_id=meeting_id,
                source_ids=source_ids,
                speaker_id=",".join(speaker_ids) if speaker_ids else None,
                speaker_name=", ".join(speakers) if speakers else None,
                start_time=start_time,
                end_time=end_time,
                text=combined_text,
            )
            chunks.append(chunk)
            chunk_idx += 1
            i = j

        return chunks
