"""Adapter nhận dạng giọng nói; gọi API tương thích OpenAI."""

from __future__ import annotations

import io
import json
import uuid
import wave
from collections.abc import Sequence
from difflib import SequenceMatcher
from urllib import error, request

from pipelines.speech_to_text.models import TranscriptSegment


class OpenAICompatibleAsrProvider:
    """Triển khai open aicompatible asr nhà cung cấp và quản lý các thao tác liên quan."""
    chunk_overlap_seconds = 1.5

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        language: str = "",
        max_file_bytes: int = 24_000_000,
        store,
    ) -> None:
        """Lưu cấu hình provider và kho media dùng cho các lần xử lý sau."""
        if not api_key or not base_url:
            raise ValueError("ASR_BASE_URL and ASR_API_KEY are required")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.language = language
        self.max_file_bytes = max(1_000_000, max_file_bytes)
        self.store = store

    def transcribe_with_progress(self, audio_object_key, glossary=(), *, on_progress):
        return self.transcribe(audio_object_key, glossary, on_progress=on_progress)

    def transcribe(self, audio_object_key: str, glossary: Sequence[str], *, on_progress=None) -> list[TranscriptSegment]:
        """Chuyển audio thành các đoạn văn bản có mốc thời gian."""
        media = self.store.get(audio_object_key)
        chunks = self._chunks(media)
        output: list[TranscriptSegment] = []
        for offset, chunk, duration in chunks:
            output.extend(self._transcribe_chunk(chunk, glossary, offset=offset, duration=duration))
            if on_progress is not None:
                on_progress(" ".join(row.text for row in self._merge_segments(output)))
        return self._merge_segments(output)

    def _transcribe_chunk(
        self,
        media: bytes,
        glossary: Sequence[str],
        *,
        offset: float,
        duration: float,
    ) -> list[TranscriptSegment]:
        """Gửi một phần audio tới dịch vụ ASR và chuẩn hóa kết quả."""
        boundary = f"----meeting-{uuid.uuid4().hex}"
        chunks = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n{self.model}\r\n",
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"response_format\"\r\n\r\nverbose_json\r\n",
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"prompt\"\r\n\r\n{' '.join(glossary)}\r\n",
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"language\"\r\n\r\n{self.language}\r\n" if self.language else "",
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"temperature\"\r\n\r\n0\r\n",
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"audio.wav\"\r\nContent-Type: audio/wav\r\n\r\n".encode() + media + b"\r\n",
        ]
        body = b"".join(chunk if isinstance(chunk, bytes) else chunk.encode() for chunk in chunks) + f"--{boundary}--\r\n".encode()
        req = request.Request(
            f"{self.base_url}/audio/transcriptions",
            data=body,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "User-Agent": "ai-meeting-assistant-worker/0.1",
            },
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=180) as response:
                data = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            raise RuntimeError(f"ASR provider returned HTTP {exc.code}; kiểm tra key, hạn mức và cấu hình") from exc
        except error.URLError as exc:
            raise RuntimeError("Không thể kết nối ASR API") from exc
        rows = data.get("segments", [])
        segments = [
            TranscriptSegment(
                source_id=f"s{index}",
                start_time=offset + float(row["start"]),
                end_time=offset + float(row["end"]),
                text=str(row["text"]).strip(),
                confidence=None,
            )
            for index, row in enumerate(rows, start=1)
            if str(row.get("text", "")).strip()
        ]
        if segments or not str(data.get("text", "")).strip():
            return segments
        return [
            TranscriptSegment(
                source_id="s1",
                start_time=offset,
                end_time=offset + duration,
                text=str(data["text"]).strip(),
                confidence=None,
            )
        ]

    def _chunks(self, media: bytes) -> list[tuple[float, bytes, float]]:
        """Chia audio thành các phần phù hợp giới hạn kích thước provider."""
        if len(media) <= self.max_file_bytes:
            return [(0.0, media, self._wav_duration(media))]
        try:
            with wave.open(io.BytesIO(media), "rb") as source:
                params = source.getparams()
                frame_bytes = max(1, params.nchannels * params.sampwidth)
                max_frames = max(1, (self.max_file_bytes - 128) // frame_bytes)
                overlap_frames = min(
                    int(params.framerate * self.chunk_overlap_seconds),
                    max(0, max_frames // 3),
                )
                step_frames = max(1, max_frames - overlap_frames)
                result: list[tuple[float, bytes, float]] = []
                offset_frames = 0
                while True:
                    source.setpos(offset_frames)
                    frames = source.readframes(max_frames)
                    if not frames:
                        break
                    buffer = io.BytesIO()
                    with wave.open(buffer, "wb") as target:
                        target.setparams(params)
                        target.writeframes(frames)
                    actual_frames = len(frames) // frame_bytes
                    duration = actual_frames / params.framerate
                    result.append((offset_frames / params.framerate, buffer.getvalue(), duration))
                    if actual_frames < max_frames:
                        break
                    offset_frames += step_frames
                return result
        except (wave.Error, EOFError) as exc:
            raise ValueError("ASR audio exceeds the provider file limit and is not a WAV file") from exc

    @staticmethod
    def _wav_duration(media: bytes) -> float:
        """Tính thời lượng của tệp WAV từ metadata âm thanh."""
        try:
            with wave.open(io.BytesIO(media), "rb") as source:
                return source.getnframes() / source.getframerate()
        except (wave.Error, EOFError, ZeroDivisionError):
            return 0.0

    @staticmethod
    def _merge_segments(segments: Sequence[TranscriptSegment]) -> list[TranscriptSegment]:
        """Remove duplicate text created by overlapping provider chunks."""

        ordered = sorted(
            (segment for segment in segments if segment.text.strip()),
            key=lambda segment: (segment.start_time, segment.end_time),
        )
        merged: list[TranscriptSegment] = []
        for candidate in ordered:
            if not merged:
                merged.append(candidate)
                continue

            previous = merged[-1]
            overlap = previous.end_time - candidate.start_time
            if overlap <= 0.25:
                merged.append(candidate)
                continue

            left = " ".join(previous.text.lower().split())
            right = " ".join(candidate.text.lower().split())
            similarity = SequenceMatcher(None, left, right).ratio()
            if similarity < 0.72 and left not in right and right not in left:
                merged.append(candidate)
                continue

            chosen = candidate if len(candidate.text) > len(previous.text) else previous
            merged[-1] = TranscriptSegment(
                source_id=previous.source_id,
                start_time=min(previous.start_time, candidate.start_time),
                end_time=max(previous.end_time, candidate.end_time),
                text=chosen.text,
                confidence=chosen.confidence if chosen.confidence is not None else previous.confidence,
                is_retracted=previous.is_retracted and candidate.is_retracted,
            )

        return [
            TranscriptSegment(
                source_id=f"s{index}",
                start_time=segment.start_time,
                end_time=segment.end_time,
                text=segment.text,
                confidence=segment.confidence,
                is_retracted=segment.is_retracted,
            )
            for index, segment in enumerate(merged, start=1)
        ]
