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
DEFAULT_MATCH_THRESHOLD = 0.48
DEFAULT_MATCH_MARGIN = 0.08
MIN_SEGMENT_SECONDS = 2.0
FALLBACK_MIN_SEGMENT_SECONDS = 1.2
MULTI_WINDOW_MIN_SECONDS = 8.0
MAX_SEGMENTS_PER_SPEAKER = 4
SPLIT_MIN_SEGMENT_SECONDS = 6.0
SPLIT_WINDOW_SECONDS = 2.5
SPLIT_STEP_SECONDS = 1.5


@dataclass(frozen=True, slots=True)
class VoiceprintCandidate:
    """Hồ sơ giọng nói đã đăng ký của một nhân viên hoặc người nói trong Danh bạ giọng nói."""

    user_id: str | None
    display_name: str
    embedding: list[float]
    department_id: str | None = None
    profile_id: str | None = None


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
    """Tính vector trung bình chuẩn hóa L2 từ tối đa 4 đoạn dài >= 2.0s (fallback >= 1.2s), đa cửa sổ với đoạn dài."""
    ordered = sorted(
        segments,
        key=lambda row: float(row["endTime"]) - float(row["startTime"]),
        reverse=True,
    )
    long_enough = [
        row for row in ordered if float(row["endTime"]) - float(row["startTime"]) >= MIN_SEGMENT_SECONDS
    ]
    eligible = (
        long_enough
        or [
            row
            for row in ordered
            if float(row["endTime"]) - float(row["startTime"]) >= FALLBACK_MIN_SEGMENT_SECONDS
        ]
    )[:MAX_SEGMENTS_PER_SPEAKER]
    if not eligible:
        return None

    vectors: list[np.ndarray] = []
    for row in eligible:
        start = float(row["startTime"])
        end = float(row["endTime"])
        duration = end - start
        fractions = (0.2, 0.5, 0.8) if duration >= MULTI_WINDOW_MIN_SECONDS else (0.5,)
        for fraction in fractions:
            first, last = _window(start, end, fraction)
            vec = _unit(embedding_fn(first, last))
            if vec is not None:
                vectors.append(vec)
    if not vectors:
        return None
    if len(vectors) == 1:
        return vectors[0]
    if len(vectors) == 2:
        if _cosine(vectors[0], vectors[1]) < 0.35:
            return None
        return _unit(np.sum(vectors, axis=0))

    # Với >= 3 mẫu: chọn nhóm nhất quán lớn nhất (cosine >= 0.40) để tự loại bỏ cửa sổ dính biên chuyển giọng.
    best_cluster: list[np.ndarray] = []
    for anchor in vectors:
        cluster = [vec for vec in vectors if _cosine(anchor, vec) >= 0.40]
        if len(cluster) > len(best_cluster):
            best_cluster = cluster
    if len(best_cluster) < 2:
        return None
    return _unit(np.sum(best_cluster, axis=0))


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
    diagnostics: dict[str, dict[str, Any]] = {}
    for label, segments in sorted(by_label.items()):
        centroid = _speaker_centroid(segments, embedding_fn)
        if centroid is None:
            unmatched.append(label)
            diagnostics[label] = {
                "status": "unmatched",
                "reason": "insufficient_or_inconsistent_audio",
                "segmentCount": len(segments),
            }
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
            diagnostics[label] = {"status": "unmatched", "reason": "dimension_mismatch"}
            continue
        top_candidate, top_score = scored[0]
        second_score = scored[1][1] if len(scored) > 1 else -1.0
        score_margin = top_score - second_score if len(scored) > 1 else 1.0
        top_preview = [
            {"displayName": cand.display_name, "score": round(float(score), 4)}
            for cand, score in scored[:2]
        ]
        if top_score >= threshold and score_margin >= margin:
            proposals.append((label, top_candidate, top_score, score_margin))
            diagnostics[label] = {
                "status": "candidate",
                "topCandidates": top_preview,
                "margin": round(float(score_margin), 4),
            }
        else:
            reason = "below_threshold" if top_score < threshold else "low_margin"
            unmatched.append(label)
            diagnostics[label] = {
                "status": "unmatched",
                "reason": reason,
                "topCandidates": top_preview,
                "margin": round(float(score_margin), 4),
            }

    # Không gán cùng một nhân viên cho hai nhãn khác nhau trong cùng một cuộc họp; ưu tiên điểm cao hơn.
    proposals.sort(key=lambda item: item[2], reverse=True)
    assigned_users: set[str] = set()
    matches: dict[str, SpeakerIdentityMatch] = {}
    matched_audit: list[dict[str, Any]] = []
    for label, candidate, score, score_margin in proposals:
        dedup_key = candidate.profile_id or candidate.user_id or candidate.display_name
        if dedup_key in assigned_users:
            unmatched.append(label)
            diagnostics[label] = {
                **diagnostics.get(label, {}),
                "status": "unmatched",
                "reason": "duplicate_user_lower_score",
            }
            continue
        assigned_users.add(dedup_key)
        matches[label] = SpeakerIdentityMatch(
            provider_label=label,
            user_id=candidate.user_id,
            display_name=candidate.display_name,
            identity_source="AUTO_VOICEPRINT",
            match_score=round(float(score), 4),
        )
        diagnostics[label] = {
            **diagnostics.get(label, {}),
            "status": "matched",
            "assignedDisplayName": candidate.display_name,
        }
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
        "threshold": threshold,
        "margin": margin,
        "candidateCount": len(normalized_candidates),
        "matched": matched_audit,
        "unmatchedLabels": sorted(set(unmatched)),
        "diagnostics": diagnostics,
    }


def _build_audio_embedding_fn(
    audio: bytes,
    *,
    embed_url: str = "",
    model_dir: str = "",
) -> Callable[[float, float], np.ndarray]:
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
        if last - first < int(0.8 * rate):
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

    return embedding


def _smooth_window_labels(labels: list[str | None]) -> list[str | None]:
    """Khử nhiễu cửa sổ đơn lẻ và lấp khoảng trống chuyển tiếp giữa các lượt nói."""
    if not labels:
        return []
    smoothed = list(labels)
    # 1. Lấp khoảng None nằm giữa hai cửa sổ cùng một người nói.
    for idx in range(1, len(smoothed) - 1):
        if smoothed[idx] is None and smoothed[idx - 1] is not None and smoothed[idx - 1] == smoothed[idx + 1]:
            smoothed[idx] = smoothed[idx - 1]
    # 2. Khử nhảy nhãn đơn lẻ 1 cửa sổ nằm giữa hai cửa sổ cùng người nói (A, B, A -> A, A, A).
    for idx in range(1, len(smoothed) - 1):
        if (
            smoothed[idx - 1] is not None
            and smoothed[idx - 1] == smoothed[idx + 1]
            and smoothed[idx] != smoothed[idx - 1]
        ):
            smoothed[idx] = smoothed[idx - 1]
    # 3. Điền None theo lân cận gần nhất (ưu tiên phía trước rồi phía sau).
    for idx in range(1, len(smoothed)):
        if smoothed[idx] is None and smoothed[idx - 1] is not None:
            smoothed[idx] = smoothed[idx - 1]
    for idx in range(len(smoothed) - 2, -1, -1):
        if smoothed[idx] is None and smoothed[idx + 1] is not None:
            smoothed[idx] = smoothed[idx + 1]
    return smoothed


def _split_text_by_spans(text: str, spans: list[tuple[float, float, str]]) -> list[str]:
    """Tách văn bản theo tỷ lệ thời lượng các span, ưu tiên ngắt tại dấu câu gần điểm chia."""
    tokens = text.split()
    if not tokens or len(spans) <= 1:
        return [text.strip()] + [""] * max(0, len(spans) - 1)
    total_dur = sum(max(0.01, end - start) for start, end, _ in spans)
    if total_dur <= 0:
        return [text.strip()] + [""] * (len(spans) - 1)

    pieces: list[str] = []
    cursor = 0
    cumulative_dur = 0.0
    total_tokens = len(tokens)
    for idx, (start, end, _) in enumerate(spans):
        if idx == len(spans) - 1:
            pieces.append(" ".join(tokens[cursor:]).strip())
            break
        cumulative_dur += max(0.01, end - start)
        target = round(total_tokens * (cumulative_dur / total_dur))
        min_cut = max(cursor + 1, 1)
        max_cut = total_tokens - (len(spans) - 1 - idx)
        if max_cut < min_cut:
            pieces.append("")
            continue
        target = max(min_cut, min(max_cut, target))
        # Tìm dấu kết thúc câu trong bán kính +-20% tổng số từ quanh điểm tỷ lệ để câu tự nhiên hơn.
        search_radius = max(2, int(total_tokens * 0.20))
        best_cut = target
        best_dist = search_radius + 1
        lo = max(min_cut, target - search_radius)
        hi = min(max_cut, target + search_radius)
        for pos in range(lo, hi + 1):
            if tokens[pos - 1].endswith((".", "?", "!", "…")):
                dist = abs(pos - target)
                if dist < best_dist:
                    best_dist = dist
                    best_cut = pos
        pieces.append(" ".join(tokens[cursor:best_cut]).strip())
        cursor = best_cut
    return pieces


def split_long_turns_by_voiceprints_from_embeddings(
    rows: list[dict[str, Any]],
    embedding_fn: Callable[[float, float], Any],
    candidates: list[VoiceprintCandidate],
    *,
    threshold: float = DEFAULT_MATCH_THRESHOLD,
    margin: float = DEFAULT_MATCH_MARGIN,
    window_seconds: float = SPLIT_WINDOW_SECONDS,
    step_seconds: float = SPLIT_STEP_SECONDS,
    min_segment_seconds: float = SPLIT_MIN_SEGMENT_SECONDS,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Tách các đoạn thoại dài chứa >= 2 nhân viên đã đăng ký giọng nói bằng cửa sổ trượt WeSpeaker."""
    normalized_candidates: list[tuple[VoiceprintCandidate, np.ndarray]] = []
    for candidate in candidates:
        vec = _unit(candidate.embedding)
        if vec is not None:
            normalized_candidates.append((candidate, vec))
    if len(normalized_candidates) < 2:
        return rows, {"status": "skipped", "reason": "fewer_than_two_enrolled_profiles"}

    user_to_label: dict[str, str] = {}

    def label_for_user(user_id: str) -> str:
        if user_id not in user_to_label:
            user_to_label[user_id] = f"SPEAKER_{len(user_to_label) + 1:02d}"
        return user_to_label[user_id]

    output_rows: list[dict[str, Any]] = []
    split_count = 0
    for row in rows:
        start = float(row.get("startTime", 0.0))
        end = float(row.get("endTime", 0.0))
        duration = end - start
        if duration < min_segment_seconds:
            output_rows.append(dict(row))
            continue

        windows: list[tuple[float, float]] = []
        pos = start
        while pos + 1.5 <= end:
            win_end = min(end, pos + window_seconds)
            windows.append((pos, win_end))
            if win_end >= end:
                break
            pos += step_seconds
        if not windows or windows[-1][1] < end - 0.75:
            windows.append((max(start, end - window_seconds), end))

        raw_labels: list[str | None] = []
        for ws, we in windows:
            vec = _unit(embedding_fn(ws, we))
            if vec is None:
                raw_labels.append(None)
                continue
            scored = sorted(
                (
                    (cand, _cosine(vec, cand_vec))
                    for cand, cand_vec in normalized_candidates
                    if cand_vec.shape == vec.shape
                ),
                key=lambda item: item[1],
                reverse=True,
            )
            if not scored:
                raw_labels.append(None)
                continue
            top_cand, top_score = scored[0]
            second_score = scored[1][1] if len(scored) > 1 else -1.0
            if top_score >= threshold and (top_score - second_score) >= margin:
                raw_labels.append(top_cand.profile_id or top_cand.user_id or top_cand.display_name)
            else:
                raw_labels.append(None)

        smoothed = _smooth_window_labels(raw_labels)
        distinct_users = {uid for uid in smoothed if uid is not None}
        if len(distinct_users) < 2:
            output_rows.append(dict(row))
            continue

        # Gộp các cửa sổ liền kề cùng nhân viên thành span thời gian liên tục không chồng lấp.
        spans: list[tuple[float, float, str]] = []
        for (ws, we), uid in zip(windows, smoothed):
            if uid is None:
                continue
            if spans and spans[-1][2] == uid:
                spans[-1] = (spans[-1][0], max(spans[-1][1], we), uid)
            else:
                if spans:
                    boundary = round((spans[-1][1] + ws) * 0.5, 3)
                    boundary = max(spans[-1][0] + 0.1, min(we - 0.1, boundary))
                    spans[-1] = (spans[-1][0], boundary, spans[-1][2])
                    spans.append((boundary, we, uid))
                else:
                    spans.append((start, we, uid))
        if len(spans) < 2:
            output_rows.append(dict(row))
            continue
        spans[-1] = (spans[-1][0], end, spans[-1][2])

        split_count += 1
        base = {k: v for k, v in row.items() if k != "words"}
        base.setdefault("asrSourceId", row.get("sourceId"))
        words = [
            word for word in row.get("words", ())
            if word.get("endTime", 0) > word.get("startTime", 0) and str(word.get("text", "")).strip()
        ]
        if words:
            for sp_start, sp_end, uid in spans:
                mid_words = [
                    w for w in words
                    if sp_start <= (float(w["startTime"]) + float(w["endTime"])) * 0.5 <= sp_end
                ]
                from .alignment import _join_word_tokens

                piece_text = _join_word_tokens(mid_words).strip()
                if not piece_text:
                    continue
                output_rows.append(
                    {
                        **base,
                        "startTime": round(float(mid_words[0]["startTime"]), 3),
                        "endTime": round(float(mid_words[-1]["endTime"]), 3),
                        "text": piece_text,
                        "speakerLabel": label_for_user(uid),
                    }
                )
        else:
            pieces = _split_text_by_spans(str(row.get("text") or ""), spans)
            for (sp_start, sp_end, uid), piece_text in zip(spans, pieces):
                if not piece_text:
                    continue
                output_rows.append(
                    {
                        **base,
                        "startTime": round(sp_start, 3),
                        "endTime": round(sp_end, 3),
                        "text": piece_text,
                        "speakerLabel": label_for_user(uid),
                    }
                )

    if split_count == 0:
        return rows, {"status": "unchanged", "splits": 0}

    for idx, seg in enumerate(output_rows, start=1):
        seg["sourceId"] = f"s{idx}"
    return output_rows, {
        "status": "split",
        "splits": split_count,
        "detectedSpeakers": len(user_to_label),
    }


def split_long_turns_by_voiceprints(
    rows: list[dict[str, Any]],
    audio: bytes,
    candidates: list[VoiceprintCandidate],
    *,
    embed_url: str = "",
    model_dir: str = "",
    threshold: float = DEFAULT_MATCH_THRESHOLD,
    margin: float = DEFAULT_MATCH_MARGIN,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Tách đoạn thoại dài theo voiceprint doanh nghiệp từ audio WAV chuẩn hóa."""
    if len(candidates) < 2:
        return rows, {"status": "skipped", "reason": "fewer_than_two_enrolled_profiles"}
    embedding = _build_audio_embedding_fn(audio, embed_url=embed_url, model_dir=model_dir)
    return split_long_turns_by_voiceprints_from_embeddings(
        rows,
        embedding,
        candidates,
        threshold=threshold,
        margin=margin,
    )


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

    embedding = _build_audio_embedding_fn(audio, embed_url=embed_url, model_dir=model_dir)
    return identify_speakers_from_embeddings(
        rows,
        embedding,
        candidates,
        threshold=threshold,
        margin=margin,
    )
