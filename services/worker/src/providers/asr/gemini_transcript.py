"""Validate Gemini output before it can become a completed transcript."""

from __future__ import annotations

import io
import math
import re
import unicodedata
import wave
from collections import defaultdict


class IncompleteTranscriptionError(RuntimeError):
    """The provider returned text which cannot safely be published as final."""


def wav_info(audio: bytes) -> tuple[wave._wave_params, bytes]:
    with wave.open(io.BytesIO(audio), "rb") as reader:
        return reader.getparams(), reader.readframes(reader.getnframes())


def wav_bytes(params, frames: bytes) -> bytes:
    target = io.BytesIO()
    with wave.open(target, "wb") as writer:
        writer.setparams(params)
        writer.writeframes(frames)
    return target.getvalue()


def slice_wav(audio: bytes, start: float, end: float) -> bytes:
    params, frames = wav_info(audio)
    stride = params.sampwidth * params.nchannels
    return wav_bytes(params, frames[int(start * params.framerate) * stride:
                                    int(end * params.framerate) * stride])


_VI_DIACRITIC_RE = re.compile(
    r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]",
    re.IGNORECASE,
)


def has_collapsed_spacing(text: str) -> bool:
    """Phát hiện chuỗi bị Gemini ASR dính chữ thiếu dấu cách (VD: 'QAtáchriêngralà...')."""
    if not text:
        return False
    normalized = unicodedata.normalize("NFC", text)
    for token in normalized.split():
        lowered = token.casefold()
        if "://" in lowered or "@" in lowered or "/" in lowered or "_" in lowered or lowered.startswith("www."):
            continue
        for run in re.findall(r"[^\W\d_]+", token):
            if len(run) >= 14 and _VI_DIACRITIC_RE.search(run):
                return True
            if len(run) >= 26:
                return True
    return False


def lexical(text: str) -> list[str]:
    return re.findall(r"\w+", unicodedata.normalize("NFC", text).casefold())


def seconds(value) -> float:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)s", str(value))
    if not match or not math.isfinite(result := float(match.group(1))):
        raise ValueError("invalid Gemini timestamp")
    return result


def parse_response(data: dict, duration: float) -> tuple[list[dict], list[str], str]:
    """Keep authoritative text and audit every word that cannot be aligned.

    A caller must repair or fail the chunk if issues is nonempty. In particular,
    partially valid annotations are never silently accepted as a full response.
    """
    words, issues, texts = [], [], []
    for step in data.get("steps", []):
        if step.get("type") not in (None, "model_output"):
            continue
        for content in step.get("content", []):
            text = str(content.get("text") or "")
            annotations = [a for a in content.get("annotations", []) if a.get("type") == "word_info"]
            annotated_text = []
            for item in annotations:
                token = str(item.get("text") or "").strip()
                if not token and text:
                    try:
                        token = text.encode("utf-8")[int(item["start_index"]):int(item["end_index"])].decode("utf-8").strip()
                    except (KeyError, TypeError, ValueError, UnicodeDecodeError):
                        pass
                if not token:
                    issues.append("empty_annotation_text")
                    continue
                annotated_text.append(token)
                try:
                    start, end = seconds(item["start_offset"]), seconds(item["end_offset"])
                    if end < start or start >= duration + 0.05 or end > duration + 0.25:
                        raise ValueError("timestamp outside audio")
                    end = min(duration, max(end, start + 0.01))
                    if end <= start:
                        raise ValueError("empty word interval")
                except (KeyError, TypeError, ValueError):
                    issues.append("invalid_annotation_timing")
                    continue
                words.append({"start_time": start, "end_time": end, "text": token,
                              "speaker": str(item.get("speaker") or "")})
            texts.append(text or " ".join(annotated_text))
            if text and lexical(text) != lexical(" ".join(annotated_text)):
                issues.append("text_annotation_mismatch")
    high_water = 0.0
    for word in words:
        if word["start_time"] < high_water - 3:
            issues.append("timestamp_reset")
        high_water = max(high_water, word["start_time"])
    if any(has_collapsed_spacing(w["text"]) for w in words) or any(has_collapsed_spacing(t) for t in texts):
        issues.append("collapsed_spacing")
    return words, sorted(set(issues)), " ".join(texts).strip()


def active_seconds(audio: bytes, start: float, end: float) -> float:
    """Energy is an anomaly signal, never proof of transcription accuracy."""
    import array

    params, frames = wav_info(slice_wav(audio, start, end))
    if params.sampwidth != 2:
        return 0.0
    samples = array.array("h", frames)
    size = max(1, params.framerate * params.nchannels // 10)
    active = 0.0
    for index in range(0, len(samples), size):
        frame = samples[index:index + size]
        if frame and sum(v * v for v in frame) / len(frame) >= (0.015 * 32768) ** 2:
            active += len(frame) / (params.framerate * params.nchannels)
    return active


def coverage_issues(audio: bytes, words: list[dict], start: float, end: float, *, is_tail: bool = False) -> list[str]:
    intervals = sorted((max(start, w["start_time"]), min(end, w["end_time"]))
                       for w in words if w["end_time"] > start and w["start_time"] < end)
    cursor = start
    if not intervals and active_seconds(audio, start, end) >= 0.5:
        if is_tail:
            return []
        return ["uncovered_active_audio"]
    for left, right in [*intervals, (end, end)]:
        if left - cursor >= 12 and active_seconds(audio, cursor, left) >= (left - cursor) * 0.5:
            if is_tail and left == end:
                continue
            return ["uncovered_active_audio"]
        cursor = max(cursor, right)
    return []


def prepend_samples(audio: bytes, samples: dict[str, bytes]) -> tuple[bytes, list[dict], float]:
    """Carry acoustic speaker references across independent ASR requests."""
    params, frames = wav_info(audio)
    stride = params.sampwidth * params.nchannels
    rate = params.framerate * stride
    prefix = bytearray()
    anchors = []
    for speaker, sample in samples.items():
        sample_params, pcm = wav_info(sample)
        if sample_params[:3] != params[:3]:
            raise ValueError("speaker sample audio format mismatch")
        start = len(prefix) / rate
        prefix.extend(pcm)
        anchors.append({"speaker": speaker, "start": start, "end": len(prefix) / rate})
        prefix.extend(b"\0" * int(rate * 0.5))
    offset = len(prefix) / rate
    return wav_bytes(params, bytes(prefix) + frames), anchors, offset


def speaker_labels(words: list[dict], anchors: list[dict], next_label: int) -> tuple[dict, int]:
    scores = defaultdict(lambda: defaultdict(float))
    for anchor in anchors:
        for word in words:
            if word["speaker"]:
                overlap = max(0, min(anchor["end"], word["end_time"]) - max(anchor["start"], word["start_time"]))
                scores[word["speaker"]][anchor["speaker"]] += overlap
    labels = {}
    for local, candidates in scores.items():
        ranked = sorted(candidates.items(), key=lambda row: row[1], reverse=True)
        if ranked[0][1] >= 0.4:
            labels[local] = (ranked[0][0] if len(ranked) == 1 or ranked[0][1] > ranked[1][1] * 1.5
                             else "SPEAKER_UNKNOWN")
    for word in words:
        local = word["speaker"]
        if local not in labels:
            labels[local] = f"SPEAKER_{next_label:02d}" if local and next_label < 8 else "SPEAKER_UNKNOWN"
            if labels[local] != "SPEAKER_UNKNOWN":
                next_label += 1
    return labels, next_label
