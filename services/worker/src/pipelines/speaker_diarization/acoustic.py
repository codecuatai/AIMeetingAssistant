"""Conservative voice-embedding audit of long Gemini speaker turns.

The independent model can correct label drift in long turns. Short utterances
remain uncertain: a subsecond embedding is not reliable evidence of identity.
"""

from __future__ import annotations

import io
import wave
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np


def _unit(vector: Any) -> np.ndarray | None:
    data = np.asarray(vector, dtype=np.float32).reshape(-1)
    length = float(np.linalg.norm(data))
    return data / length if data.size and np.isfinite(length) and length > 0 else None


def _cosine(left: np.ndarray, right: np.ndarray) -> float:
    return float(np.dot(left, right))


def _window(start: float, end: float, fraction: float) -> tuple[float, float]:
    center = start + (end - start) * fraction
    return max(start, center - 2.0), min(end, center + 2.0)


def verify_long_turn_speakers(
    rows: list[dict[str, Any]], embedding: Callable[[float, float], Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Change only long turns with clean two-speaker references and a clear margin."""
    candidates: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        label = row.get("speakerLabel")
        if label and label != "SPEAKER_UNKNOWN" and row["endTime"] - row["startTime"] >= 4:
            candidates.setdefault(label, []).append(row)
    if len(candidates) != 2 or any(len(group) < 2 for group in candidates.values()):
        return rows, {"status": "skipped", "reason": "requires_two_established_speakers"}

    labels = list(candidates)
    references: dict[str, np.ndarray] = {}
    for label in labels:
        vectors = []
        for row in candidates[label][:2]:
            first, last = _window(row["startTime"], row["endTime"], 0.5)
            vector = _unit(embedding(first, last))
            if vector is None:
                return rows, {"status": "skipped", "reason": "invalid_reference_embedding"}
            vectors.append(vector)
        if _cosine(*vectors) < 0.42:
            return rows, {"status": "skipped", "reason": "inconsistent_reference_voice"}
        centroid = _unit(vectors[0] + vectors[1])
        if centroid is None:
            return rows, {"status": "skipped", "reason": "invalid_reference_embedding"}
        references[label] = centroid
    if _cosine(references[labels[0]], references[labels[1]]) > 0.35:
        return rows, {"status": "skipped", "reason": "reference_voices_too_similar"}

    corrected = []
    evidence = []
    for row in rows:
        current = row.get("speakerLabel")
        duration = row["endTime"] - row["startTime"]
        if current not in references or duration < 3:
            corrected.append(row)
            continue
        fractions = (0.25, 0.5, 0.75) if duration >= 30 else (0.5,)
        scores = []
        for fraction in fractions:
            first, last = _window(row["startTime"], row["endTime"], fraction)
            vector = _unit(embedding(first, last))
            if vector is None:
                scores = []
                break
            scores.append({label: _cosine(vector, reference) for label, reference in references.items()})
        if not scores:
            corrected.append(row)
            continue
        other = next(label for label in labels if label != current)
        if all(score[other] >= 0.42 and score[other] - score[current] >= 0.16 for score in scores):
            corrected.append({**row, "speakerLabel": other})
            evidence.append({"sourceId": row["sourceId"], "from": current, "to": other,
                             "margin": round(min(score[other] - score[current] for score in scores), 3)})
        else:
            corrected.append(row)
    return corrected, {"status": "completed", "checked": len(rows), "changes": evidence}


@lru_cache(maxsize=1)
def _inference(model_name: str, model_dir: str):
    import os
    import huggingface_hub.constants as hf_constants
    from pyannote.audio import Inference, Model

    Path(model_dir).mkdir(parents=True, exist_ok=True)
    cached_snapshots = Path(model_dir) / f"models--{model_name.replace('/', '--')}" / "snapshots"
    has_local_cache = cached_snapshots.is_dir() and any(cached_snapshots.iterdir())
    previous_offline = hf_constants.HF_HUB_OFFLINE
    previous_env_offline = os.environ.get("HF_HUB_OFFLINE")
    if has_local_cache:
        hf_constants.HF_HUB_OFFLINE = True
        os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        try:
            model = Model.from_pretrained(model_name, cache_dir=model_dir)
        except Exception:
            if not has_local_cache:
                raise
            hf_constants.HF_HUB_OFFLINE = previous_offline
            if previous_env_offline is None:
                os.environ.pop("HF_HUB_OFFLINE", None)
            else:
                os.environ["HF_HUB_OFFLINE"] = previous_env_offline
            model = Model.from_pretrained(model_name, cache_dir=model_dir)
    finally:
        hf_constants.HF_HUB_OFFLINE = previous_offline
        if previous_env_offline is None:
            os.environ.pop("HF_HUB_OFFLINE", None)
        else:
            os.environ["HF_HUB_OFFLINE"] = previous_env_offline
    if model is None:
        raise RuntimeError("Speaker embedding model unavailable")
    model.eval()
    return Inference(model, window="whole")


def _has_two_established_speakers(rows: list[dict[str, Any]]) -> bool:
    candidates: dict[str, int] = {}
    for row in rows:
        label = row.get("speakerLabel")
        if label and label != "SPEAKER_UNKNOWN" and row["endTime"] - row["startTime"] >= 4:
            candidates[label] = candidates.get(label, 0) + 1
    return len(candidates) == 2 and all(count >= 2 for count in candidates.values())


def verify_audio_speakers(
    rows: list[dict[str, Any]], audio: bytes, *, model_dir: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run WeSpeaker on clean excerpts of normalized mono PCM16 WAV."""
    if not _has_two_established_speakers(rows):
        return rows, {"status": "skipped", "reason": "requires_two_established_speakers"}

    import torch

    with wave.open(io.BytesIO(audio), "rb") as source:
        if source.getnchannels() != 1 or source.getsampwidth() != 2:
            raise ValueError("Speaker verification expects mono PCM16 WAV")
        rate = source.getframerate()
        samples = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")
    infer = _inference("pyannote/wespeaker-voxceleb-resnet34-LM", model_dir)
    cache: dict[tuple[int, int], np.ndarray] = {}

    def embedding(start: float, end: float) -> np.ndarray:
        first, last = max(0, round(start * rate)), min(len(samples), round(end * rate))
        if last - first < rate:
            return np.array([], dtype=np.float32)
        key = (first, last)
        if key not in cache:
            waveform = torch.from_numpy(samples[first:last].astype(np.float32) / 32768).unsqueeze(0)
            with torch.inference_mode():
                cache[key] = np.asarray(infer({"waveform": waveform, "sample_rate": rate})).reshape(-1)
        return cache[key]

    return verify_long_turn_speakers(rows, embedding)


def match_speakers_to_profiles(
    rows: list[dict[str, Any]],
    embedding: Callable[[float, float], Any],
    enrolled_profiles: list[dict[str, Any]],
    *,
    threshold: float = 0.48,
    margin: float = 0.08,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Đối sánh các cụm người nói trong cuộc họp với danh bạ giọng đã kích hoạt (1-1)."""
    valid_profiles: list[tuple[str, str, np.ndarray]] = []
    for item in enrolled_profiles:
        unit = _unit(item.get("centroid"))
        name = str(item.get("displayName") or "").strip()
        pid = str(item.get("profileId") or "").strip()
        if unit is not None and name and pid:
            valid_profiles.append((pid, name, unit))
    if not valid_profiles:
        return rows, {"status": "skipped", "reason": "no_enrolled_profiles"}

    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        label = str(row.get("speakerLabel") or "")
        if not label or label == "SPEAKER_UNKNOWN":
            continue
        if row.get("identitySource") == "MANUAL" and row.get("displayName"):
            continue
        groups.setdefault(label, []).append(row)
    if not groups:
        return rows, {"status": "skipped", "reason": "no_candidate_speakers"}

    cluster_centroids: dict[str, np.ndarray] = {}
    for label, group in groups.items():
        # Ưu tiên tối đa 4 đoạn dài >= 2.5s; nếu thiếu thì fallback đoạn >= 1.2s.
        ordered = sorted(
            group,
            key=lambda r: float(r["endTime"]) - float(r["startTime"]),
            reverse=True,
        )
        long_enough = [r for r in ordered if float(r["endTime"]) - float(r["startTime"]) >= 2.5]
        selected = (long_enough or [r for r in ordered if float(r["endTime"]) - float(r["startTime"]) >= 1.2])[:4]
        vectors: list[np.ndarray] = []
        for r in selected:
            first, last = _window(float(r["startTime"]), float(r["endTime"]), 0.5)
            vec = _unit(embedding(first, last))
            if vec is not None:
                vectors.append(vec)
        if not vectors:
            continue
        centroid = _unit(np.sum(vectors, axis=0))
        if centroid is not None:
            cluster_centroids[label] = centroid

    if not cluster_centroids:
        return rows, {"status": "skipped", "reason": "insufficient_audio_duration"}

    candidates: list[tuple[float, str, str, str]] = []
    for label, centroid in cluster_centroids.items():
        scored = sorted(
            ((_cosine(centroid, prof_vec), pid, name) for pid, name, prof_vec in valid_profiles),
            key=lambda item: item[0],
            reverse=True,
        )
        best_score, best_pid, best_name = scored[0]
        if best_score < threshold:
            continue
        if len(scored) >= 2 and (best_score - scored[1][0]) < margin:
            continue
        candidates.append((float(best_score), label, best_pid, best_name))

    candidates.sort(key=lambda item: item[0], reverse=True)
    assigned_labels: dict[str, dict[str, Any]] = {}
    used_profiles: set[str] = set()
    for score, label, pid, name in candidates:
        if label in assigned_labels or pid in used_profiles:
            continue
        assigned_labels[label] = {
            "voiceProfileId": pid,
            "displayName": name,
            "identitySource": "AUTO_VOICE_MATCH",
            "matchConfidence": round(score, 4),
        }
        used_profiles.add(pid)

    if not assigned_labels:
        return rows, {"status": "completed", "matches": []}

    updated: list[dict[str, Any]] = []
    for row in rows:
        label = str(row.get("speakerLabel") or "")
        match = assigned_labels.get(label)
        if match is not None and row.get("identitySource") != "MANUAL":
            updated.append({**row, **match})
        else:
            updated.append(row)

    evidence = [
        {"speakerLabel": label, **info} for label, info in sorted(assigned_labels.items())
    ]
    return updated, {"status": "completed", "matches": evidence}


def identify_audio_speakers(
    rows: list[dict[str, Any]],
    audio: bytes,
    enrolled_profiles: list[dict[str, Any]],
    *,
    model_dir: str,
    threshold: float = 0.48,
    margin: float = 0.08,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Chạy WeSpeaker trên audio chuẩn hóa và đối sánh với danh bạ giọng nhân viên."""
    if not enrolled_profiles:
        return rows, {"status": "skipped", "reason": "no_enrolled_profiles"}

    import torch

    with wave.open(io.BytesIO(audio), "rb") as source:
        if source.getnchannels() != 1 or source.getsampwidth() != 2:
            raise ValueError("Speaker identification expects mono PCM16 WAV")
        rate = source.getframerate()
        samples = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")

    infer = _inference("pyannote/wespeaker-voxceleb-resnet34-LM", model_dir)
    cache: dict[tuple[int, int], np.ndarray] = {}

    def embedding(start: float, end: float) -> np.ndarray:
        first, last = max(0, round(start * rate)), min(len(samples), round(end * rate))
        if last - first < int(0.8 * rate):
            return np.array([], dtype=np.float32)
        key = (first, last)
        if key not in cache:
            waveform = torch.from_numpy(samples[first:last].astype(np.float32) / 32768).unsqueeze(0)
            with torch.inference_mode():
                cache[key] = np.asarray(infer({"waveform": waveform, "sample_rate": rate})).reshape(-1)
        return cache[key]

    return match_speakers_to_profiles(
        rows, embedding, enrolled_profiles, threshold=threshold, margin=margin
    )
