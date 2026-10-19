from typing import Protocol

from .models import SpeakerTurn


class SpeakerDiarizer(Protocol):
    def diarize(self, normalized_audio_object_key: str) -> list[SpeakerTurn]: ...
