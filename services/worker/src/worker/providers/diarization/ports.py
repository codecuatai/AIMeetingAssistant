from typing import Protocol

from worker.pipelines.speaker_diarization.models import SpeakerTurn


class DiarizationProvider(Protocol):
    def diarize(self, audio_object_key: str) -> list[SpeakerTurn]: ...
