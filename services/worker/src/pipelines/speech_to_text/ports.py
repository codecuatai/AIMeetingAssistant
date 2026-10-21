"""Hợp đồng bản chép lời từ âm thanh; định nghĩa giao diện giữa nghiệp vụ và adapter."""

from collections.abc import AsyncIterator, Sequence
from typing import Protocol

from .models import TranscriptSegment


class StreamingAsr(Protocol):
    """Định nghĩa giao diện cho streaming asr để thay thế adapter mà không đổi nghiệp vụ."""
    # Chuyển audio thành các đoạn văn bản có mốc thời gian.
    async def transcribe(self, audio_stream: AsyncIterator[bytes], glossary: Sequence[str]) -> AsyncIterator[TranscriptSegment]: ...


class BatchAsr(Protocol):
    """Định nghĩa giao diện cho batch asr để thay thế adapter mà không đổi nghiệp vụ."""
    # Chuyển audio thành các đoạn văn bản có mốc thời gian.
    def transcribe(self, normalized_audio_object_key: str, glossary: Sequence[str]) -> list[TranscriptSegment]: ...
