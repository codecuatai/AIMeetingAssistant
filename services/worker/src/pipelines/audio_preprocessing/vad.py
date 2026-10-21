"""Tiền xử lý tín hiệu âm thanh; đọc PCM WAV và xác định khoảng có tiếng nói."""

from __future__ import annotations

from dataclasses import dataclass
import io
import math
import wave


@dataclass(frozen=True, slots=True)
class VoiceSpan:
    """Biểu diễn giọng nói span và các trường dữ liệu liên quan."""
    start_time: float
    end_time: float


def pcm16_samples(wav_payload: bytes) -> tuple[list[float], int]:
    """Giải mã WAV PCM 16-bit thành mẫu âm thanh và sample rate."""
    with wave.open(io.BytesIO(wav_payload), "rb") as reader:
        if reader.getsampwidth() != 2:
            raise ValueError("VAD expects 16-bit PCM WAV")
        channels = reader.getnchannels()
        rate = reader.getframerate()
        raw = reader.readframes(reader.getnframes())
    values = [int.from_bytes(raw[index:index + 2], "little", signed=True) / 32768.0 for index in range(0, len(raw), 2)]
    if channels > 1:
        values = [sum(values[index:index + channels]) / channels for index in range(0, len(values), channels)]
    return values, rate


def detect_voice_spans(
    wav_payload: bytes,
    *,
    frame_ms: int = 30,
    energy_threshold: float = 0.015,
    min_speech_ms: int = 180,
    min_silence_ms: int = 350,
) -> list[VoiceSpan]:
    """Phát hiện giọng nói spans từ dữ liệu đầu vào."""
    samples, rate = pcm16_samples(wav_payload)
    frame_size = max(1, rate * frame_ms // 1000)
    active: list[bool] = []
    for index in range(0, len(samples), frame_size):
        frame = samples[index:index + frame_size]
        rms = math.sqrt(sum(value * value for value in frame) / max(len(frame), 1))
        active.append(rms >= energy_threshold)

    spans: list[VoiceSpan] = []
    start: int | None = None
    silence = 0
    required_silence_frames = max(1, math.ceil(min_silence_ms / frame_ms))
    for index, is_active in enumerate(active + [False] * required_silence_frames):
        if is_active and start is None:
            start = index
            silence = 0
        elif not is_active and start is not None:
            silence += frame_ms
            if silence >= min_silence_ms:
                end = index - silence // frame_ms
                if (end - start) * frame_ms >= min_speech_ms:
                    spans.append(VoiceSpan(start * frame_ms / 1000, max((end + 1) * frame_ms / 1000, (start + 1) * frame_ms / 1000)))
                start = None
                silence = 0
    return spans
