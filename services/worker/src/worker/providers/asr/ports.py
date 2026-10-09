from collections.abc import AsyncIterator, Sequence
from typing import Protocol

from worker.pipelines.speech_to_text.models import TranscriptSegment


class StreamingAsrProvider(Protocol):
    async def transcribe(self, audio_stream: AsyncIterator[bytes], glossary: Sequence[str]) -> AsyncIterator[TranscriptSegment]: ...


class BatchAsrProvider(Protocol):
    def transcribe(self, audio_object_key: str, glossary: Sequence[str]) -> list[TranscriptSegment]: ...
