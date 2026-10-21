"""Gán nhãn người nói theo thời gian; định nghĩa giao diện giữa nghiệp vụ và adapter."""

from typing import Protocol

from .models import SpeakerTurn


class SpeakerDiarizer(Protocol):
    """Định nghĩa giao diện cho người nói diarizer để thay thế adapter mà không đổi nghiệp vụ."""
    # Tạo các lượt nói có nhãn speaker từ audio đầu vào.
    def diarize(self, normalized_audio_object_key: str) -> list[SpeakerTurn]: ...
