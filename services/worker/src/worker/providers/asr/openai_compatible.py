from __future__ import annotations

import io
import json
import uuid
import wave
from collections.abc import Sequence
from urllib import error, request

from worker.pipelines.speech_to_text.models import TranscriptSegment


class OpenAICompatibleAsrProvider:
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
        if not api_key or not base_url:
            raise ValueError("ASR_BASE_URL and ASR_API_KEY are required")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.language = language
        self.max_file_bytes = max(1_000_000, max_file_bytes)
        self.store = store

    def transcribe(self, audio_object_key: str, glossary: Sequence[str]) -> list[TranscriptSegment]:
        media = self.store.get(audio_object_key)
        chunks = self._chunks(media)
        output: list[TranscriptSegment] = []
        for offset, chunk, duration in chunks:
            output.extend(self._transcribe_chunk(chunk, glossary, offset=offset, duration=duration))
        return output

    def _transcribe_chunk(
        self,
        media: bytes,
        glossary: Sequence[str],
        *,
        offset: float,
        duration: float,
    ) -> list[TranscriptSegment]:
        boundary = f"----meeting-{uuid.uuid4().hex}"
        chunks = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n{self.model}\r\n",
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"response_format\"\r\n\r\nverbose_json\r\n",
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"prompt\"\r\n\r\n{' '.join(glossary)}\r\n",
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"language\"\r\n\r\n{self.language}\r\n" if self.language else "",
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
            detail = exc.read().decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"ASR provider returned HTTP {exc.code}: {detail[:500]}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"ASR provider request failed: {exc.reason}") from exc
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
        if len(media) <= self.max_file_bytes:
            return [(0.0, media, self._wav_duration(media))]
        try:
            with wave.open(io.BytesIO(media), "rb") as source:
                params = source.getparams()
                frame_bytes = max(1, params.nchannels * params.sampwidth)
                max_frames = max(1, (self.max_file_bytes - 128) // frame_bytes)
                result: list[tuple[float, bytes, float]] = []
                offset_frames = 0
                while True:
                    frames = source.readframes(max_frames)
                    if not frames:
                        break
                    buffer = io.BytesIO()
                    with wave.open(buffer, "wb") as target:
                        target.setparams(params)
                        target.writeframes(frames)
                    duration = len(frames) / (params.framerate * frame_bytes)
                    result.append((offset_frames / params.framerate, buffer.getvalue(), duration))
                    offset_frames += len(frames) // frame_bytes
                return result
        except (wave.Error, EOFError) as exc:
            raise ValueError("ASR audio exceeds the provider file limit and is not a WAV file") from exc

    @staticmethod
    def _wav_duration(media: bytes) -> float:
        try:
            with wave.open(io.BytesIO(media), "rb") as source:
                return source.getnframes() / source.getframerate()
        except (wave.Error, EOFError, ZeroDivisionError):
            return 0.0
