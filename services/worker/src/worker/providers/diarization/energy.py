from __future__ import annotations

from worker.infrastructure.storage import ObjectStore
from worker.pipelines.audio_preprocessing.vad import detect_voice_spans
from worker.pipelines.speaker_diarization.models import SpeakerTurn


class EnergyDiarizationProvider:
    """Offline conservative diarizer.

    It emits one temporary speaker label per connected voice span. A real
    diarization adapter can replace it without changing the pipeline contract.
    """

    def __init__(self, store: ObjectStore) -> None:
        self.store = store

    def diarize(self, audio_object_key: str) -> list[SpeakerTurn]:
        return [SpeakerTurn("SPEAKER_00", span.start_time, span.end_time) for span in detect_voice_spans(self.store.get(audio_object_key))]
