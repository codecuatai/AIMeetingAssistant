"""Nhận dạng giọng nói theo thời gian thực: asr."""

from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass
from urllib import error, request

from core.config import settings
from modules.realtime.local_asr import LocalFasterWhisperRealtime


class RealtimeAsrError(RuntimeError):
    """Raised when the realtime provider cannot transcribe a partial buffer."""


@dataclass(frozen=True, slots=True)
class RealtimeTranscript:
    """Định nghĩa realtime bản chép lời cho thành phần này."""
    text: str
    segments: list[dict[str, object]]
    duration_seconds: float


class RealtimeAsr:
    """Transcribe short accumulated WebM buffers without exposing provider keys."""

    def __init__(self) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self._local_provider: LocalFasterWhisperRealtime | None = None

    async def transcribe(self, payload: bytes, *, duration_seconds: float) -> RealtimeTranscript:
        """Chuyển audio thành các đoạn văn bản có mốc thời gian."""
        if not payload:
            return RealtimeTranscript("", [], duration_seconds)
        return await asyncio.to_thread(self._transcribe_sync, payload, duration_seconds)

    def _transcribe_sync(self, payload: bytes, duration_seconds: float) -> RealtimeTranscript:
        """Gửi audio tới ASR đồng bộ rồi chuẩn hóa các đoạn trả về."""
        if settings.asr_provider in {"faster_whisper", "local_faster_whisper", "whisper_local"}:
            if self._local_provider is None:
                self._local_provider = LocalFasterWhisperRealtime(settings)
            try:
                text, segments = self._local_provider.transcribe(payload)
            except Exception as exc:
                raise RealtimeAsrError(f"local ASR failed: {exc}") from exc
            if text and not segments:
                segments = [
                    {
                        "sourceId": "live-1",
                        "startTime": 0.0,
                        "endTime": duration_seconds,
                        "text": text,
                        "speakerLabel": "SPEAKER_01",
                    }
                ]
            return RealtimeTranscript(text, segments, duration_seconds)
        if settings.asr_provider not in {"groq", "openai_compatible"}:
            raise RealtimeAsrError(f"unsupported realtime ASR provider: {settings.asr_provider}")
        api_key = settings.groq_api_key or settings.asr_api_key
        if not api_key:
            raise RealtimeAsrError("ASR_API_KEY or GROQ_API_KEY is required for realtime transcription")

        boundary = f"----meeting-realtime-{uuid.uuid4().hex}"
        fields = [
            ("model", settings.asr_model),
            ("response_format", "verbose_json"),
            ("language", settings.asr_language),
        ]
        parts: list[bytes] = []
        for name, value in fields:
            parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
            )
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"realtime.webm\"\r\n"
            "Content-Type: audio/webm\r\n\r\n".encode()
            + payload
            + b"\r\n"
        )
        body = b"".join(parts) + f"--{boundary}--\r\n".encode()
        req = request.Request(
            f"{settings.asr_base_url.rstrip('/')}/audio/transcriptions",
            data=body,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {api_key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "User-Agent": "ai-meeting-assistant-api/0.1-realtime",
            },
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=30) as response:
                result = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace").strip()
            raise RealtimeAsrError(f"ASR provider returned HTTP {exc.code}: {detail[:300]}") from exc
        except error.URLError as exc:
            raise RealtimeAsrError(f"ASR provider request failed: {exc.reason}") from exc

        segments: list[dict[str, object]] = []
        for index, row in enumerate(result.get("segments", []), start=1):
            text = str(row.get("text", "")).strip()
            if not text:
                continue
            segments.append(
                {
                    "sourceId": f"live-{index}",
                    "startTime": float(row.get("start", 0.0)),
                    "endTime": float(row.get("end", duration_seconds)),
                    "text": text,
                    # Groq Whisper returns speech segments but not diarization. The
                    # worker replaces this provisional label with real speakers later.
                    "speakerLabel": "SPEAKER_01",
                }
            )
        text = " ".join(str(row["text"]) for row in segments)
        if not text:
            text = str(result.get("text", "")).strip()
        if text and not segments:
            segments = [
                {
                    "sourceId": "live-1",
                    "startTime": 0.0,
                    "endTime": duration_seconds,
                    "text": text,
                    "speakerLabel": "SPEAKER_01",
                }
            ]
        return RealtimeTranscript(text, segments, duration_seconds)


realtime_asr = RealtimeAsr()
