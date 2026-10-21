"""Tiền xử lý tín hiệu âm thanh: dạng sóng renderer."""

from __future__ import annotations

import io
import json
import wave

from .waveform import build_peaks


def build_wav_peaks(wav_payload: bytes, *, bucket_count: int = 2048) -> bytes:
    """Tạo WAV peaks từ dữ liệu đầu vào."""
    with wave.open(io.BytesIO(wav_payload), "rb") as reader:
        raw = reader.readframes(reader.getnframes())
        width = reader.getsampwidth()
        channels = reader.getnchannels()
    if width != 2:
        raise ValueError("waveform renderer expects 16-bit PCM WAV")
    samples = [int.from_bytes(raw[index:index + 2], "little", signed=True) / 32768.0 for index in range(0, len(raw), 2)]
    if channels > 1:
        samples = [sum(samples[index:index + channels]) / channels for index in range(0, len(samples), channels)]
    return json.dumps({"peaks": build_peaks(samples, bucket_count), "bucketCount": bucket_count}).encode("utf-8")
