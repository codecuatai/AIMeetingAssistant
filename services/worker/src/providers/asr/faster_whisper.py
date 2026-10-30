"""Adapter nhận dạng giọng nói; chạy mô hình Faster-Whisper cục bộ và trả đoạn có timestamp."""

from __future__ import annotations

import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from infrastructure.storage import ObjectStore
from pipelines.speech_to_text.models import TranscriptSegment, TranscriptWord


class FasterWhisperAsrProvider:
    """Local ASR adapter with a stable interface for swappable Whisper models.

    ``model`` can be ``small``, ``medium``, ``large-v3-turbo`` or a local
    CTranslate2 model directory. The model is loaded lazily on the first job so
    importing the worker and running deterministic tests never allocates VRAM.
    """

    def __init__(
        self,
        *,
        model: str = "small",
        model_dir: str = "models/asr",
        language: str = "vi",
        device: str = "auto",
        compute_type: str = "int8",
        beam_size: int = 5,
        store: ObjectStore,
    ) -> None:
        """Lưu cấu hình provider và kho media dùng cho các lần xử lý sau."""
        self.model = model
        self.model_dir = _resolve_model_dir(model_dir)
        self.language = language or None
        self.device = device
        self.compute_type = compute_type
        self.beam_size = max(1, beam_size)
        self.store = store
        self._model: Any | None = None

    def transcribe_with_progress(self, audio_object_key, glossary=(), *, on_progress):
        return self.transcribe(audio_object_key, glossary, on_progress=on_progress)

    def transcribe(self, audio_object_key: str, glossary: Sequence[str], *, on_progress=None) -> list[TranscriptSegment]:
        """Chạy Faster-Whisper trên audio và trả từng đoạn văn bản kèm mốc thời gian."""
        media = self.store.get(audio_object_key)
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as audio_file:
            audio_path = Path(audio_file.name)
            audio_file.write(media)
            audio_file.flush()
        try:
            segments, _ = self._get_model().transcribe(
                str(audio_path),
                language=self.language,
                beam_size=self.beam_size,
                initial_prompt=" ".join(glossary) if glossary else None,
                vad_filter=True,
                condition_on_previous_text=False,
                word_timestamps=True,
            )
            converted = (
                TranscriptSegment(
                    source_id=f"s{index}",
                    start_time=float(segment.start),
                    end_time=float(segment.end),
                    text=str(segment.text).strip(),
                    confidence=_confidence(segment),
                    words=tuple(
                        TranscriptWord(float(word.start), float(word.end), str(word.word))
                        for word in (segment.words or ())
                        if word.end > word.start and str(word.word).strip()
                    ),
                )
                for index, segment in enumerate(segments, start=1)
                if str(segment.text).strip()
            )
            output = []
            for segment in converted:
                output.append(segment)
                if on_progress is not None:
                    on_progress(" ".join(row.text for row in output))
            return output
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
            self.model_dir.mkdir(parents=True, exist_ok=True)
            self._model = WhisperModel(
                self.model,
                device=self.device,
                compute_type=self.compute_type,
                download_root=str(self.model_dir),
            )
        return self._model


def _resolve_model_dir(value: str) -> Path:
    """Chuyển thư mục model thành đường dẫn tuyệt đối trong repo."""
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    repository_root = Path(__file__).resolve().parents[5]
    return repository_root / path


def _confidence(segment: Any) -> float | None:
    """Ước lượng độ tin cậy giới hạn từ log probability của đoạn ASR."""
    avg_logprob = getattr(segment, "avg_logprob", None)
    if avg_logprob is None:
        return None
    # This is a bounded heuristic, not a calibrated probability.
    import math

    return max(0.0, min(1.0, math.exp(float(avg_logprob))))
