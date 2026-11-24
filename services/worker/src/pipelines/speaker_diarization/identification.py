"""So khớp vector giọng nói của các nhãn SPEAKER_XX với hồ sơ nhân viên đã đăng ký."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import io
import json
import logging
from typing import Any
from urllib import request
import wave

import numpy as np

from .acoustic import _cosine, _inference, _unit, _window

logger = logging.getLogger(__name__)

DEFAULT_EMBEDDING_MODEL = "pyannote/wespeaker-voxceleb-resnet34-LM"
DEFAULT_MATCH_THRESHOLD = 0.58
DEFAULT_MATCH_MARGIN = 0.10
MIN_SEGMENT_SECONDS = 3.0
MAX_SEGMENTS_PER_SPEAKER = 3


@dataclass(frozen=True, slots=True)
class VoiceprintCandidate:
    """Hồ sơ giọng nói đã đăng ký của một nhân viên đang hoạt động trong doanh nghiệp."""

    user_id: str
    display_name: str
    embedding: list[float]
    department_id: str | None = None


@dataclass(frozen=True, slots=True)
class SpeakerIdentityMatch:
    """Kết quả đối chiếu một nhãn speaker tạm (SPEAKER_XX) với danh sách nhân viên."""

    provider_label: str
    user_id: str | None
    display_name: str | None
    identity_source: str
    match_score: float | None


def _speaker_centroid(
    segments: list[dict[str, Any]],
    embedding_fn: Callable[[float, float], Any],
) -> np.ndarray | None:
    """Tính vector trung bình chuẩn hóa L2 từ tối đa 3 đoạn nói dài nhất (>= 3 giây) của 1 nhãn."""
    eligible = sorted(
        (row for row in segments if float(row["endTime"]) - float(row["startTime"]) >= MIN_SEGMENT_SECONDS),
        key=lambda row: float(row["endTime"]) - float(row["startTime"]),
        reverse=True,
    )[:MAX_SEGMENTS_PER_SPEAKER]
    if not eligible:
        return None

    vectors: list[np.ndarray] = []
    for row in eligible:
        first, last = _window(float(row["startTime"]), float(row["endTime"]), 0.5)
        vec = _unit(embedding_fn(first, last))
        if vec is not None:
            vectors.append(vec)
    if not vectors:
        return None
    if len(vectors) >= 2:
        # Nếu hai mẫu tốt nhất khác nhau quá xa thì coi cụm bị trộn giọng, tránh gán nhầm.
        if _cosine(vectors[0], vectors[1]) < 0.35:
            return None
    summed = np.sum(vectors, axis=0)
    return _unit(summed)


def identify_speakers_from_embeddings(
    rows: list[dict[str, Any]],
    embedding_fn: Callable[[float, float], Any],
    candidates: list[VoiceprintCandidate],
    *,
    threshold: float = DEFAULT_MATCH_THRESHOLD,
    margin: float = DEFAULT_MATCH_MARGIN,
) -> tuple[dict[str, SpeakerIdentityMatch], dict[str, Any]]:
    """So khớp từng nhãn SPEAKER_XX với hồ sơ nhân viên bằng cosine similarity + khoảng cách an toàn."""
    normalized_candidates: list[tuple[VoiceprintCandidate, np.ndarray]] = []
    for candidate in candidates:
        vec = _unit(candidate.embedding)
        if vec is not None:
            normalized_candidates.append((candidate, vec))
    if not normalized_candidates:
        return {}, {"status": "skipped", "reason": "no_enrolled_profiles"}

    by_label: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        label = str(row.get("speakerLabel") or "")
        if label and label != "SPEAKER_UNKNOWN":
            by_label.setdefault(label, []).append(row)
    if not by_label:
        return {}, {"status": "skipped", "reason": "no_speaker_labels"}

    proposals: list[tuple[str, VoiceprintCandidate, float, float]] = []
    unmatched: list[str] = []
    for label, segments in sorted(by_label.items()):
        centroid = _speaker_centroid(segments, embedding_fn)
        if centroid is None:
            unmatched.append(label)
            continue
        scored = sorted(
            (
                (candidate, _cosine(centroid, vec))
                for candidate, vec in normalized_candidates
                if vec.shape == centroid.shape
            ),
            key=lambda pair: pair[1],
            reverse=True,
        )
        if not scored:
            unmatched.append(label)
            continue
        top_candidate, top_score = scored[0]
        second_score = scored[1][1] if len(scored) > 1 else -1.0
        score_margin = top_score - second_score if len(scored) > 1 else 1.0
        if top_score >= threshold and score_margin >= margin:
            proposals.append((label, top_candidate, top_score, score_margin))
        else:
            unmatched.append(label)

    # Không gán cùng một nhân viên cho hai nhãn khác nhau trong cùng một cuộc họp; ưu tiên điểm cao hơn.
    proposals.sort(key=lambda item: item[2], reverse=True)
    assigned_users: set[str] = set()
    matches: dict[str, SpeakerIdentityMatch] = {}
    matched_audit: list[dict[str, Any]] = []
    for label, candidate, score, score_margin in proposals:
        if candidate.user_id in assigned_users:
            unmatched.append(label)
            continue
        assigned_users.add(candidate.user_id)
        matches[label] = SpeakerIdentityMatch(
            provider_label=label,
            user_id=candidate.user_id,
            display_name=candidate.display_name,
            identity_source="AUTO_VOICEPRINT",
            match_score=round(float(score), 4),
        )
        matched_audit.append(
            {
                "speakerLabel": label,
                "userId": candidate.user_id,
                "displayName": candidate.display_name,
                "score": round(float(score), 4),
                "margin": round(float(score_margin), 4),
            }
        )

    for label in sorted(set(unmatched)):
        matches.setdefault(
            label,
            SpeakerIdentityMatch(
                provider_label=label,
                user_id=None,
                display_name=None,
                identity_source="UNASSIGNED",
                match_score=None,
            ),
        )

    return matches, {
        "status": "completed",
        "model": DEFAULT_EMBEDDING_MODEL,
        "candidateCount": len(normalized_candidates),
        "matched": matched_audit,
        "unmatchedLabels": sorted(set(unmatched)),
    }


def _http_embed_slice(endpoint: str, pcm_bytes: bytes, sample_rate: int, timeout: float = 5.0) -> np.ndarray:
    req = request.Request(
        endpoint,
        data=pcm_bytes,
        method="POST",
        headers={
            "Content-Type": "application/octet-stream",
            "X-Sample-Rate": str(sample_rate),
        },
    )
    with request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            return np.array([], dtype=np.float32)
        payload = json.loads(resp.read().decode("utf-8"))
    raw = payload.get("embedding")
    if not isinstance(raw, list):
        return np.array([], dtype=np.float32)
    return np.asarray(raw, dtype=np.float32).reshape(-1)


def identify_audio_speakers(
    rows: list[dict[str, Any]],
    audio: bytes,
    candidates: list[VoiceprintCandidate],
    *,
    embed_url: str = "",
    model_dir: str = "",
    threshold: float = DEFAULT_MATCH_THRESHOLD,
    margin: float = DEFAULT_MATCH_MARGIN,
) -> tuple[dict[str, SpeakerIdentityMatch], dict[str, Any]]:
    """Trích embedding từ audio WAV chuẩn hóa và so khớp với voiceprint của doanh nghiệp."""
    if not candidates:
        return {}, {"status": "skipped", "reason": "no_enrolled_profiles"}

    with wave.open(io.BytesIO(audio), "rb") as source:
        if source.getnchannels() != 1 or source.getsampwidth() != 2:
            raise ValueError("Speaker identification expects mono PCM16 WAV")
        rate = source.getframerate()
        samples = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")

    endpoint = ""
    cleaned_url = embed_url.strip().rstrip("/")
    if cleaned_url:
        endpoint = cleaned_url if cleaned_url.endswith("/v1/speaker-embedding") else f"{cleaned_url}/v1/speaker-embedding"

    local_infer: Any = None
    torch_mod: Any = None
    cache: dict[tuple[int, int], np.ndarray] = {}

    def embedding(start: float, end: float) -> np.ndarray:
        nonlocal local_infer, torch_mod
        first, last = max(0, round(start * rate)), min(len(samples), round(end * rate))
        if last - first < rate:
            return np.array([], dtype=np.float32)
        key = (first, last)
        if key in cache:
            return cache[key]

        chunk = samples[first:last]
        if endpoint:
            try:
                vec = _http_embed_slice(endpoint, chunk.tobytes(), rate)
                if vec.size:
                    cache[key] = vec
                    return vec
            except Exception:
                logger.debug("speaker-embed HTTP unavailable; falling back to local WeSpeaker", exc_info=True)

        if local_infer is None:
            import torch

            torch_mod = torch
            local_infer = _inference(DEFAULT_EMBEDDING_MODEL, model_dir)
        waveform = torch_mod.from_numpy(chunk.astype(np.float32) / 32768.0).unsqueeze(0)
        with torch_mod.inference_mode():
            vec = np.asarray(local_infer({"waveform": waveform, "sample_rate": rate})).reshape(-1)
        cache[key] = vec
        return vec

    return identify_speakers_from_embeddings(
        rows,
        embedding,
        candidates,
        threshold=threshold,
        margin=margin,
    )
