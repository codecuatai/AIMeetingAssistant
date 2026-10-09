from __future__ import annotations

import hashlib
import subprocess
import tempfile
import wave
from pathlib import Path

from .models import InvalidMedia


class FfmpegNormalizer:
    """Normalize arbitrary supported media to mono 16 kHz PCM WAV."""

    def __init__(self, *, max_bytes: int = 209_715_200) -> None:
        self.max_bytes = max_bytes

    def normalize(self, payload: bytes, filename: str) -> tuple[bytes, str]:
        if not payload:
            raise InvalidMedia("media payload is empty")
        if len(payload) > self.max_bytes:
            raise InvalidMedia(f"media payload exceeds the {self.max_bytes}-byte limit")
        suffix = Path(filename).suffix or ".bin"
        with tempfile.TemporaryDirectory(prefix="meeting-normalize-") as directory:
            source = Path(directory) / f"input{suffix}"
            target = Path(directory) / "normalized.wav"
            source.write_bytes(payload)
            try:
                subprocess.run(
                    [
                        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
                        "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(target),
                    ],
                    check=True,
                    capture_output=True,
                    timeout=180,
                )
            except FileNotFoundError as exc:
                raise InvalidMedia("ffmpeg is not installed in the worker image") from exc
            except subprocess.CalledProcessError as exc:
                detail = exc.stderr.decode("utf-8", errors="replace").strip()
                raise InvalidMedia(f"ffmpeg could not decode media: {detail[:500]}") from exc
            except subprocess.TimeoutExpired as exc:
                raise InvalidMedia("ffmpeg normalization timed out") from exc
            normalized = target.read_bytes()
        return normalized, hashlib.sha256(normalized).hexdigest()


def wav_duration(payload: bytes) -> float:
    with wave.open(__import__("io").BytesIO(payload), "rb") as reader:
        return reader.getnframes() / max(reader.getframerate(), 1)
