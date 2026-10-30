"""Nhận dạng giọng nói theo thời gian thực: asr."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import time
import unicodedata
import uuid
from dataclasses import dataclass
from urllib import error, request
from ai_runtime import ApiKeyPool, is_quota_error

from core.config import Settings, settings
from modules.realtime.local_asr import LocalFasterWhisperRealtime


class RealtimeAsrError(RuntimeError):
    """Raised when the realtime provider cannot transcribe a partial buffer."""


@dataclass(frozen=True, slots=True)
class RealtimeTranscript:
    """Định nghĩa realtime bản chép lời cho thành phần này."""
    text: str
    segments: list[dict[str, object]]
    duration_seconds: float


def _fold_live_text(text: str) -> str:
    """Chuẩn hóa text để nhận diện các mẫu hallucination realtime ổn định."""
    folded = unicodedata.normalize("NFD", text.casefold())
    folded = "".join(char for char in folded if unicodedata.category(char) != "Mn")
    folded = folded.replace("đ", "d")
    return re.sub(r"\s+", " ", folded).strip()


def is_live_hallucination(text: str) -> bool:
    """Bỏ các câu quảng bá video thường được ASR đoán khi chunk quá ngắn.

    Đây là guardrail cho preview chưa chốt, không thay thế transcript batch. Các
    mẫu chỉ nhắm vào câu CTA hoàn chỉnh, tránh loại mọi câu có từ ``kenh``.
    """
    folded = _fold_live_text(text)
    if not folded:
        return False
    if "subscribe" in folded and " kenh " in f" {folded} ":
        return "de khong bo lo" in folded or len(folded.split()) <= 24
    if "dang ky kenh" in folded and ("ung ho kenh" in folded or "de khong bo lo" in folded):
        return True
    if folded.startswith("cam on cac ban da theo doi") and len(folded.split()) <= 18:
        return True
    return "subtitles by" in folded


def _sanitize_live_segments(segments: list[dict[str, object]]) -> list[dict[str, object]]:
    """Lọc segment preview trước khi nối vào bản ghi đang hiển thị."""
    return [segment for segment in segments if not is_live_hallucination(str(segment.get("text", "")))]


class RealtimeAsr:
    """Transcribe short accumulated WebM buffers without exposing provider keys."""

    def __init__(self) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self._local_provider: LocalFasterWhisperRealtime | None = None
        self._key_pools = {}

    async def transcribe(self, payload: bytes, *, duration_seconds: float) -> RealtimeTranscript:
        """Chuyển audio thành các đoạn văn bản có mốc thời gian."""
        if not payload:
            return RealtimeTranscript("", [], duration_seconds)
        return await asyncio.to_thread(self._transcribe_sync, payload, duration_seconds)

    def _transcribe_sync(self, payload: bytes, duration_seconds: float, config: Settings | None = None) -> RealtimeTranscript:
        """Gửi audio tới ASR đồng bộ rồi chuẩn hóa các đoạn trả về."""
        config = config or settings
        if config.asr_provider == "gemini":
            try:
                return self._gemini_transcribe(payload, duration_seconds, config)
            except error.HTTPError as exc:
                if config.ai_mode == "auto" and config.local_fallback is not None and is_quota_error(exc):
                    local = config.model_copy(update={key: value for key, value in config.local_fallback.as_settings().items()
                                                       if key in Settings.model_fields})
                    return self._transcribe_sync(payload, duration_seconds, local)
                raise RealtimeAsrError(f"Gemini ASR returned HTTP {exc.code}; kiểm tra key, quota và model") from None
            except (error.URLError, TimeoutError, ValueError) as exc:
                raise RealtimeAsrError("Không nhận được bản ghi xem trước từ Gemini") from exc
        if config.asr_provider in {"faster_whisper", "local_faster_whisper", "whisper_local"}:
            if self._local_provider is None:
                self._local_provider = LocalFasterWhisperRealtime(config)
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
            segments = _sanitize_live_segments(segments)
            text = " ".join(str(row["text"]) for row in segments)
            return RealtimeTranscript(text, segments, duration_seconds)
        if config.asr_provider not in {"groq", "openai_compatible"}:
            raise RealtimeAsrError(f"unsupported realtime ASR provider: {config.asr_provider}")
        # Key luôn lấy từ profile đã chọn, không bị GROQ_API_KEY cũ ghi đè.
        api_key = config.asr_api_key
        if not api_key:
            raise RealtimeAsrError("ASR_API_KEY is required for realtime transcription")

        boundary = f"----meeting-realtime-{uuid.uuid4().hex}"
        fields = [
            ("model", config.asr_model),
            ("response_format", "verbose_json"),
            ("language", config.asr_language),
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
            f"{config.asr_base_url.rstrip('/')}/audio/transcriptions",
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
            if config.ai_mode == "auto" and config.local_fallback is not None and is_quota_error(exc):
                local = config.model_copy(update={
                    key: value for key, value in config.local_fallback.as_settings().items()
                    if key in Settings.model_fields
                })
                return self._transcribe_sync(payload, duration_seconds, local)
            raise RealtimeAsrError(f"ASR provider returned HTTP {exc.code}; kiểm tra key, hạn mức và cấu hình") from exc
        except error.URLError as exc:
            raise RealtimeAsrError("Không thể kết nối ASR API") from exc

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
        segments = _sanitize_live_segments(segments)
        text = " ".join(str(row["text"]) for row in segments)
        if not text:
            text = str(result.get("text", "")).strip()
            if is_live_hallucination(text):
                text = ""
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

    def _gemini_transcribe(self, payload, duration_seconds, config):
        """Short independent recording containers; final diarization runs on the full recording."""
        keys = config.gemini_api_keys or (config.asr_api_key,)
        if not all(keys):
            raise RealtimeAsrError("Gemini API key is required")
        pool = self._key_pools.setdefault(keys, ApiKeyPool(keys))
        headers = {"x-goog-api-key": pool.next_key(), "Content-Type": "application/json"}
        mime = "audio/ogg" if payload.startswith(b"OggS") else "audio/wav" if payload.startswith(b"RIFF") else "audio/webm"
        body = {"model": config.asr_model, "input": [{"type": "audio", "mime_type": mime,
                "data": base64.b64encode(payload).decode("ascii")}],
                "generation_config": {"transcription_config": {"mode": {"type": "verbatim"}}}}
        req = request.Request(f"{config.asr_base_url.rstrip('/')}/v1beta/interactions", method="POST",
                              data=json.dumps(body).encode(), headers=headers)
        with request.urlopen(req, timeout=120) as response:
            result = json.load(response)
        deadline = time.monotonic() + 120
        while result.get("status") == "in_progress":
            if time.monotonic() >= deadline:
                raise RealtimeAsrError("Gemini ASR preview timed out")
            interaction_id = str(result.get("id", "")).removeprefix("interactions/")
            if not interaction_id or "/" in interaction_id:
                raise RealtimeAsrError("Invalid Gemini interaction ID")
            time.sleep(1)
            poll = request.Request(f"{config.asr_base_url.rstrip('/')}/v1beta/interactions/{interaction_id}", headers=headers)
            with request.urlopen(poll, timeout=120) as response:
                result = json.load(response)
        if result.get("status") != "completed":
            raise RealtimeAsrError("Gemini ASR preview failed")
        text = " ".join(content.get("text", "") for step in result.get("steps", [])
                        if step.get("type", "model_output") == "model_output" for content in step.get("content", []))
        text = (text or str(result.get("output_text", ""))).strip()
        if is_live_hallucination(text):
            text = ""
        rows = [{"sourceId": "live-1", "startTime": 0.0, "endTime": duration_seconds,
                 "text": text, "speakerLabel": "SPEAKER_UNKNOWN"}] if text else []
        return RealtimeTranscript(text, rows, duration_seconds)


realtime_asr = RealtimeAsr()
