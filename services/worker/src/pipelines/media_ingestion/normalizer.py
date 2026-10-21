"""Kiểm tra và chuẩn hóa media đầu vào: normalizer."""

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
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.max_bytes = max_bytes

    def normalize(self, payload: bytes, filename: str) -> tuple[bytes, str]:
        """Tạo kết quả chuẩn hóa từ dữ liệu đầu vào của ffmpeg normalizer."""
        return self._run_ffmpeg(payload, filename, sample_rate=16_000)

    def process_stage(self, payload: bytes, filename: str, stage: str) -> tuple[bytes, str]:
        """Render one auditable audio-processing stage to a standalone WAV.

        The browser recording path currently sends a single mixed track, so a
        mathematically exact acoustic echo canceller cannot be applied after
        capture: it needs the microphone signal and the far-end reference as
        separate channels. The room-reduction stage therefore uses a safe
        high/low-pass plus dynamics treatment, while the following denoiser and
        gate are real FFmpeg transformations. Keeping each result as a WAV lets
        users hear exactly what changed at every stage.
        """

        filters = {
            "DECODED_AUDIO": None,
            "ECHO_REDUCED_AUDIO": "highpass=f=90,lowpass=f=12000,acompressor=threshold=0.125:ratio=2:attack=20:release=250",
            "NOISE_REDUCED_AUDIO": "afftdn=nr=12:nf=-35:tn=1",
            "VOICE_ACTIVITY_AUDIO": "agate=threshold=0.02:ratio=10:attack=20:release=250",
        }
        if stage not in filters:
            raise InvalidMedia(f"unsupported audio processing stage: {stage}")
        return self._run_ffmpeg(payload, filename, sample_rate=48_000, audio_filter=filters[stage])

    def _run_ffmpeg(
        self,
        payload: bytes,
        filename: str,
        *,
        sample_rate: int,
        audio_filter: str | None = None,
    ) -> tuple[bytes, str]:
        """Chạy FFmpeg và báo lỗi khi chuẩn hóa audio thất bại."""
        if not payload:
            raise InvalidMedia("media payload is empty")
        if len(payload) > self.max_bytes:
            raise InvalidMedia(f"media payload exceeds the {self.max_bytes}-byte limit")
        suffix = Path(filename).suffix or ".bin"
        with tempfile.TemporaryDirectory(prefix="meeting-audio-stage-") as directory:
            source = Path(directory) / f"input{suffix}"
            target = Path(directory) / "stage.wav"
            source.write_bytes(payload)
            command = [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
                "-vn", "-ac", "1", "-ar", str(sample_rate),
            ]
            if audio_filter:
                command.extend(["-af", audio_filter])
            command.extend(["-c:a", "pcm_s16le", str(target)])
            try:
                subprocess.run(command, check=True, capture_output=True, timeout=180)
            except FileNotFoundError as exc:
                raise InvalidMedia("ffmpeg is not installed in the worker image") from exc
            except subprocess.CalledProcessError as exc:
                detail = exc.stderr.decode("utf-8", errors="replace").strip()
                raise InvalidMedia(f"ffmpeg could not process audio: {detail[:500]}") from exc
            except subprocess.TimeoutExpired as exc:
                raise InvalidMedia("ffmpeg audio processing timed out") from exc
            rendered = target.read_bytes()
        return rendered, hashlib.sha256(rendered).hexdigest()


def wav_duration(payload: bytes) -> float:
    """Đọc header WAV để tính thời lượng audio đầu vào."""
    with wave.open(__import__("io").BytesIO(payload), "rb") as reader:
        return reader.getnframes() / max(reader.getframerate(), 1)
