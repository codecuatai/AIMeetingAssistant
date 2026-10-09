from collections.abc import AsyncIterator, Sequence
from typing import Protocol

from .models import TranscriptSegment


class StreamingAsr(Protocol):
    async def transcribe(self, audio_stream: AsyncIterator[bytes], glossary: Sequence[str]) -> AsyncIterator[TranscriptSegment]: ...


class BatchAsr(Protocol):
    def transcribe(self, normalized_audio_object_key: str, glossary: Sequence[str]) -> list[TranscriptSegment]: ...
