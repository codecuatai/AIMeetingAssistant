"""Local pyannote speaker diarization over normalized meeting audio."""

from __future__ import annotations

import io
import wave
from functools import lru_cache
from pathlib import Path
from typing import Any

from infrastructure.storage import ObjectStore
from pipelines.speaker_diarization.models import SpeakerTurn


@lru_cache(maxsize=2)
def _load_pipeline(model: str, device: str, token: str, model_dir: str) -> Any:
    """Load weights once per worker process; fail visibly when access is missing."""
    import os

    try:
        import torch
        import huggingface_hub.constants as hf_constants
        from pyannote.audio import Pipeline
    except ImportError as exc:
        raise RuntimeError("Install the worker's diarization dependency before selecting pyannote") from exc

    Path(model_dir).mkdir(parents=True, exist_ok=True)
    cached_snapshots = Path(model_dir) / f"models--{model.replace('/', '--')}" / "snapshots"
    has_local_cache = cached_snapshots.is_dir() and any(cached_snapshots.iterdir())
    previous_offline = hf_constants.HF_HUB_OFFLINE
    previous_env_offline = os.environ.get("HF_HUB_OFFLINE")
    if has_local_cache:
        hf_constants.HF_HUB_OFFLINE = True
        os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        try:
            pipeline = Pipeline.from_pretrained(model, token=token or None, cache_dir=model_dir)
        except Exception as offline_exc:
            if not has_local_cache:
                raise RuntimeError(
                    "Cannot load pyannote diarization model. Accept its Hugging Face access "
                    "conditions and set HF_TOKEN, or provide an accessible local model path."
                ) from offline_exc
            hf_constants.HF_HUB_OFFLINE = previous_offline
            if previous_env_offline is None:
                os.environ.pop("HF_HUB_OFFLINE", None)
            else:
                os.environ["HF_HUB_OFFLINE"] = previous_env_offline
            try:
                pipeline = Pipeline.from_pretrained(model, token=token or None, cache_dir=model_dir)
            except Exception as exc:
                raise RuntimeError(
                    "Cannot load pyannote diarization model. Accept its Hugging Face access "
                    "conditions and set HF_TOKEN, or provide an accessible local model path."
                ) from exc
    finally:
        hf_constants.HF_HUB_OFFLINE = previous_offline
        if previous_env_offline is None:
            os.environ.pop("HF_HUB_OFFLINE", None)
        else:
            os.environ["HF_HUB_OFFLINE"] = previous_env_offline
    if pipeline is None:
        raise RuntimeError("Pyannote returned no pipeline; check model access and HF_TOKEN")
    target = "cuda" if device == "auto" and torch.cuda.is_available() else device
    if target == "auto":
        target = "cpu"
    pipeline.to(torch.device(target))
    return pipeline


class PyannoteDiarizationProvider:
    """Return one exclusive speaker turn at a time for transcript alignment."""

    def __init__(
        self,
        *,
        store: ObjectStore,
        model: str,
        device: str = "auto",
        num_speakers: int | None = None,
        min_speakers: int | None = None,
        max_speakers: int | None = None,
        model_dir: str = "models/diarization",
        token: str = "",
    ) -> None:
        if num_speakers is not None and num_speakers < 1:
            raise ValueError("DIARIZATION_NUM_SPEAKERS must be positive")
        if num_speakers is not None and (min_speakers is not None or max_speakers is not None):
            raise ValueError("Use either an exact speaker count or a range")
        if min_speakers is not None and max_speakers is not None and min_speakers > max_speakers:
            raise ValueError("DIARIZATION_MIN_SPEAKERS must not exceed DIARIZATION_MAX_SPEAKERS")
        self.store = store
        self.model = model
        self.device = device
        self.num_speakers = num_speakers
        self.min_speakers = min_speakers
        self.max_speakers = max_speakers
        self.model_dir = str(Path(model_dir).expanduser().resolve())
        self.token = token

    def diarize(
        self,
        audio_object_key: str,
        *,
        min_speakers: int | None = None,
        max_speakers: int | None = None,
    ) -> list[SpeakerTurn]:
        media = self.store.get(audio_object_key)
        pipeline = _load_pipeline(self.model, self.device, self.token, self.model_dir)
        if min_speakers is not None or max_speakers is not None:
            if min_speakers is not None and max_speakers is not None and min_speakers > max_speakers:
                raise ValueError("min_speakers must not exceed max_speakers")
            kwargs = {key: value for key, value in {"min_speakers": min_speakers, "max_speakers": max_speakers}.items() if value is not None}
        elif self.num_speakers is not None:
            kwargs = {"num_speakers": self.num_speakers}
        else:
            kwargs = {key: value for key, value in {"min_speakers": self.min_speakers, "max_speakers": self.max_speakers}.items() if value is not None}
        result = pipeline(_waveform_from_pcm16(media), **kwargs)

        annotation = getattr(result, "exclusive_speaker_diarization", result)
        raw = sorted(
            (
                (float(span.start), float(span.end), str(label))
                for span, _, label in annotation.itertracks(yield_label=True)
                if span.end > span.start
            ),
            key=lambda row: (row[0], row[1]),
        )
        labels: dict[str, str] = {}
        turns: list[SpeakerTurn] = []
        for start, end, original in raw:
            label = labels.setdefault(original, f"SPEAKER_{len(labels):02d}")
            turns.append(SpeakerTurn(label, start, end))
        return turns


def _waveform_from_pcm16(media: bytes) -> dict[str, Any]:
    """Feed normalized WAV from memory; avoids torchcodec file decoding."""
    import numpy as np
    import torch

    with wave.open(io.BytesIO(media), "rb") as wav:
        if wav.getsampwidth() != 2 or wav.getnchannels() != 1:
            raise ValueError("Diarization expects mono 16-bit PCM WAV from the normalizer")
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").copy()
        rate = wav.getframerate()
    waveform = torch.from_numpy(samples.astype(np.float32) / 32768.0).unsqueeze(0)
    return {"waveform": waveform, "sample_rate": rate}
