"""Adapter nhận dạng giọng nói; đọc bản chép lời JSON đặt cạnh media."""

from __future__ import annotations

import json
from collections.abc import Sequence

from infrastructure.storage import ObjectStore
from pipelines.speech_to_text.models import TranscriptSegment


class SidecarAsrProvider:
    """Deterministic local ASR adapter.

    A transcript sidecar is stored next to the media as `<key>.transcript.json`.
    This lets the complete pipeline run offline while keeping a real ASR port for
    Whisper/cloud providers.
    """

    def __init__(self, store: ObjectStore) -> None:
        """Lưu cấu hình provider và kho media dùng cho các lần xử lý sau."""
        self.store = store

    def transcribe(self, audio_object_key: str, glossary: Sequence[str]) -> list[TranscriptSegment]:
        """Chuyển audio thành các đoạn văn bản có mốc thời gian."""
        candidates = [f"{audio_object_key}.transcript.json"]
        if "." in audio_object_key:
            candidates.append(audio_object_key.rsplit(".", 1)[0] + ".transcript.json")
        key = next((candidate for candidate in candidates if self.store.exists(candidate)), None)
        if key is None:
            return []
        raw = json.loads(self.store.get(key).decode("utf-8"))
        rows = raw.get("segments", raw) if isinstance(raw, dict) else raw
        if not isinstance(rows, list):
            raise ValueError("transcript sidecar must be a JSON array or an object with segments")
        result: list[TranscriptSegment] = []
        for index, row in enumerate(rows, start=1):
            result.append(
                TranscriptSegment(
                    source_id=str(row.get("sourceId", f"s{index}")),
                    start_time=float(row["startTime"]),
                    end_time=float(row["endTime"]),
                    text=str(row["text"]),
                    confidence=float(row["confidence"]) if row.get("confidence") is not None else None,
                    is_retracted=bool(row.get("isRetracted", False)),
                )
            )
        return result
