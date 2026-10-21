"""Adapter nhận dạng giọng nói; định nghĩa giao diện giữa nghiệp vụ và adapter."""

from collections.abc import AsyncIterator, Sequence
from typing import Protocol

from pipelines.speech_to_text.models import TranscriptSegment


class StreamingAsrProvider(Protocol):
    """Định nghĩa giao diện cho streaming asr nhà cung cấp để thay thế adapter mà không đổi nghiệp vụ."""
    # Chuyển audio thành các đoạn văn bản có mốc thời gian.
    async def transcribe(self, audio_stream: AsyncIterator[bytes], glossary: Sequence[str]) -> AsyncIterator[TranscriptSegment]: ...


class BatchAsrProvider(Protocol):
    """Định nghĩa giao diện cho batch asr nhà cung cấp để thay thế adapter mà không đổi nghiệp vụ."""
    # Chuyển audio thành các đoạn văn bản có mốc thời gian.
    def transcribe(self, audio_object_key: str, glossary: Sequence[str]) -> list[TranscriptSegment]: ...
