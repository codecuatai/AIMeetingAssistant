"""Adapter xác định người nói; định nghĩa giao diện giữa nghiệp vụ và adapter."""

from typing import Protocol

from pipelines.speaker_diarization.models import SpeakerTurn


class DiarizationProvider(Protocol):
    """Định nghĩa giao diện cho diarization nhà cung cấp để thay thế adapter mà không đổi nghiệp vụ."""
    # Tạo các lượt nói có nhãn speaker từ audio đầu vào.
    def diarize(self, audio_object_key: str, *, min_speakers: int | None = None, max_speakers: int | None = None) -> list[SpeakerTurn]: ...
