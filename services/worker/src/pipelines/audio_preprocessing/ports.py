from typing import Protocol


class AudioNormalizer(Protocol):
    def normalize(self, input_object_key: str, output_object_key: str) -> str: ...


class WaveformBuilder(Protocol):
    def build(self, normalized_audio_object_key: str, peaks_object_key: str) -> str: ...
