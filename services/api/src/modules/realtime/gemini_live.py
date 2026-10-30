"""Stateful Gemini transcription connection; no file upload or polling."""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from urllib.parse import urlencode

from websockets.asyncio.client import ClientConnection, connect

from core.config import Settings


class LiveAsrError(RuntimeError):
    """Safe, credential-free error suitable for the recording UI."""


def streaming_available(config: Settings) -> bool:
    return bool(
        config.realtime_asr_enabled
        and config.ai_mode != "local"
        and (config.gemini_api_keys or (config.asr_provider == "gemini" and config.asr_api_key))
    )


@dataclass(frozen=True)
class LiveHypothesis:
    text: str
    final: bool
    start: float | None = None
    end: float | None = None
    rotate: bool = False


def _seconds(value: object) -> float | None:
    """Protobuf durations are seconds strings, not wall-clock timestamps."""
    import math

    try:
        result = float(str(value).removesuffix("s"))
        return result if math.isfinite(result) and result >= 0 else None
    except (TypeError, ValueError):
        return None


class GeminiLiveConnection:
    def __init__(self, config: Settings) -> None:
        self.config = config
        self.socket: ClientConnection | None = None

    async def open(self) -> None:
        if not streaming_available(self.config):
            raise LiveAsrError(
                "ASR streaming chưa được cấu hình; bản thu sẽ được xử lý sau khi dừng."
            )
        keys = self.config.gemini_api_keys or (self.config.asr_api_key,)
        # Endpoint is deliberately fixed; credentials never come from the browser.
        query = urlencode({"key": keys[0]})
        url = (
            "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?"
            + query
        )
        try:
            self.socket = await connect(
                url,
                open_timeout=self.config.realtime_asr_connect_timeout_seconds,
                close_timeout=2,
                max_size=2_000_000,
                max_queue=16,
            )
            await self.socket.send(
                json.dumps(
                    {
                        "setup": {
                            "model": "models/"
                            + self.config.realtime_asr_model.removeprefix("models/"),
                            "generationConfig": {"responseModalities": ["TEXT"]},
                            "inputAudioTranscription": {
                                "languageCodes": [self.config.realtime_asr_language]
                            },
                        }
                    }
                )
            )
            response = json.loads(
                await asyncio.wait_for(
                    self.socket.recv(), self.config.realtime_asr_connect_timeout_seconds
                )
            )
            if "setupComplete" not in response:
                raise LiveAsrError("API chưa xác nhận phiên ASR streaming.")
        except Exception:
            await self.close()
            # Connection exceptions can include a URL with an API key. Never chain them.
            raise LiveAsrError(
                "Không mở được Gemini Live. Kiểm tra quyền dùng model, quota và kết nối."
            ) from None

    async def send_audio(self, pcm: bytes) -> None:
        assert self.socket is not None
        await self.socket.send(
            json.dumps(
                {
                    "realtimeInput": {
                        "audio": {
                            "data": base64.b64encode(pcm).decode("ascii"),
                            "mimeType": "audio/pcm;rate=16000",
                        }
                    }
                }
            )
        )

    async def end_audio(self) -> None:
        assert self.socket is not None
        await self.socket.send('{"realtimeInput":{"audioStreamEnd":true}}')

    async def hypotheses(self) -> AsyncIterator[LiveHypothesis]:
        assert self.socket is not None
        async for raw in self.socket:
            message = json.loads(raw)
            if "goAway" in message:
                yield LiveHypothesis("", False, rotate=True)
                continue
            if "error" in message:
                raise LiveAsrError(
                    "Phiên ASR đã gián đoạn; bản thu đầy đủ sẽ được xử lý sau khi dừng."
                )
            content = message.get("serverContent", {})
            for field, final in (
                ("interimInputTranscription", False),
                ("inputTranscription", True),
            ):
                row = content.get(field)
                if row is not None:
                    yield LiveHypothesis(
                        str(row.get("text", "")).strip(),
                        final,
                        _seconds(row.get("startOffset")),
                        _seconds(row.get("endOffset")),
                    )
        raise LiveAsrError("Kết nối ASR đã đóng trước khi kết thúc bản ghi.")

    async def close(self) -> None:
        if self.socket is not None:
            try:
                await self.socket.close()
            except Exception:
                pass
            self.socket = None
