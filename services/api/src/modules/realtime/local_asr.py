"""Nhận dạng giọng nói theo thời gian thực: cục bộ asr."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from core.config import Settings


class LocalFasterWhisperRealtime:
    """Lazy local ASR adapter for realtime WebM chunks."""

    def __init__(self, settings: Settings) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.settings = settings
        self._model: Any | None = None

    def transcribe(self, payload: bytes) -> tuple[str, list[dict[str, object]]]:
        """Chuyển audio thành các đoạn văn bản có mốc thời gian."""
        with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as audio_file:
            audio_path = Path(audio_file.name)
            audio_file.write(payload)
            audio_file.flush()
        try:
            segments, _ = self._get_model().transcribe(
                str(audio_path),
                language=self.settings.asr_language or None,
                beam_size=max(1, self.settings.asr_beam_size),
                vad_filter=True,
                condition_on_previous_text=False,
            )
            rows: list[dict[str, object]] = []
            for index, segment in enumerate(segments, start=1):
                text = str(segment.text).strip()
                if not text:
                    continue
                rows.append(
                    {
                        "sourceId": f"live-{index}",
                        "startTime": float(segment.start),
                        "endTime": float(segment.end),
                        "text": text,
                        "speakerLabel": "SPEAKER_01",
                    }
                )
            return " ".join(str(row["text"]) for row in rows), rows
        finally:
            audio_path.unlink(missing_ok=True)

    def _get_model(self) -> Any:
        """Tải mô hình khi cần và tái sử dụng cho các yêu cầu tiếp theo."""
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:  # pragma: no cover - dependency is installed by setup
                raise RuntimeError(
                    "faster-whisper is not installed. Run scripts/setup-local.ps1 first."
                ) from exc
            model_dir = _resolve_model_dir(self.settings.asr_model_dir)
            model_dir.mkdir(parents=True, exist_ok=True)
            self._model = WhisperModel(
                self.settings.asr_model,
                device=self.settings.asr_device,
                compute_type=self.settings.asr_compute_type,
                download_root=str(model_dir),
            )
        return self._model


def _resolve_model_dir(value: str) -> Path:
    """Chuyển thư mục model thành đường dẫn tuyệt đối trong repo."""
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return Path(__file__).resolve().parents[5] / path
