"""Adapter xác định người nói; phát hiện vùng có tiếng nói bằng năng lượng âm thanh."""

from __future__ import annotations

from infrastructure.storage import ObjectStore
from pipelines.audio_preprocessing.vad import detect_voice_spans
from pipelines.speaker_diarization.models import SpeakerTurn


class EnergyDiarizationProvider:
    """Offline conservative diarizer.

    It emits one temporary speaker label per connected voice span. A real
    diarization adapter can replace it without changing the pipeline contract.
    """

    def __init__(self, store: ObjectStore) -> None:
        """Lưu cấu hình provider và kho media dùng cho các lần xử lý sau."""
        self.store = store

    def diarize(self, audio_object_key: str) -> list[SpeakerTurn]:
        """Phát hiện vùng có tiếng nói và gán nhãn tạm SPEAKER_00; chưa phân biệt danh tính giọng nói."""
        return [SpeakerTurn("SPEAKER_00", span.start_time, span.end_time) for span in detect_voice_spans(self.store.get(audio_object_key))]
