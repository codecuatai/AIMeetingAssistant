"""Chuẩn hóa âm thanh, lọc khoảng lặng và tính centroid cho mẫu giọng nói."""

from __future__ import annotations

import io
import math
import wave
from collections.abc import Iterable

import numpy as np

TARGET_SAMPLE_RATE = 16_000
MIN_FRAME_RMS = 0.003
MIN_SAMPLE_RMS = 0.004
WINDOW_SECONDS = 3.5
WINDOW_HOP_SECONDS = 2.0
MAX_WINDOWS = 6
MIN_CONSISTENCY_COSINE = 0.38
MODEL_NAME = "pyannote/wespeaker-voxceleb-resnet34-LM"


class InvalidVoiceSampleError(ValueError):
    """Lỗi dữ liệu âm thanh mẫu không đạt chất lượng hoặc sai định dạng."""


def unit_vector(values: Iterable[float] | None) -> list[float] | None:
    """Chuẩn hóa L2 một vector về độ dài đơn vị."""
    if values is None:
        return None
    raw = [float(v) for v in values]
    if not raw:
        return None
    norm = math.sqrt(sum(v * v for v in raw))
    if not math.isfinite(norm) or norm <= 0.0:
        return None
    return [v / norm for v in raw]


def cosine_similarity(left: list[float], right: list[float]) -> float:
    """Tính cosine similarity giữa hai vector cùng chiều đã chuẩn hóa."""
    if len(left) != len(right) or not left:
        return 0.0
    return float(sum(a * b for a, b in zip(left, right)))


def decode_to_pcm16_mono_16k(payload: bytes) -> bytes:
    """Giải mã âm thanh (WAV, WebM, MP3, M4A...) về PCM16 mono 16kHz."""
    if not payload:
        raise InvalidVoiceSampleError("Tệp âm thanh trống.")

    if len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WAVE":
        try:
            with wave.open(io.BytesIO(payload), "rb") as source:
                if (
                    source.getnchannels() == 1
                    and source.getsampwidth() == 2
                    and source.getframerate() == TARGET_SAMPLE_RATE
                ):
                    frames = source.readframes(source.getnframes())
                    if frames:
                        return frames
        except wave.Error:
            pass

    try:
        import av

        resampler = av.AudioResampler(format="s16", layout="mono", rate=TARGET_SAMPLE_RATE)
        chunks: list[bytes] = []
        with av.open(io.BytesIO(payload)) as container:
            audio_streams = [stream for stream in container.streams if stream.type == "audio"]
            if not audio_streams:
                raise InvalidVoiceSampleError("Không tìm thấy luồng âm thanh trong tệp tải lên.")
            stream = audio_streams[0]
            for packet in container.demux(stream):
                for frame in packet.decode():
                    for resampled in resampler.resample(frame):
                        arr = resampled.to_ndarray().reshape(-1).astype("<i2")
                        if arr.size:
                            chunks.append(arr.tobytes())
            for resampled in resampler.resample(None):
                arr = resampled.to_ndarray().reshape(-1).astype("<i2")
                if arr.size:
                    chunks.append(arr.tobytes())
        pcm = b"".join(chunks)
        if not pcm:
            raise InvalidVoiceSampleError("Không giải mã được dữ liệu âm thanh.")
        return pcm
    except InvalidVoiceSampleError:
        raise
    except Exception as exc:
        raise InvalidVoiceSampleError(f"Định dạng âm thanh không được hỗ trợ hoặc bị lỗi: {exc}") from exc


def pack_wav_pcm16(pcm16: bytes, sample_rate: int = TARGET_SAMPLE_RATE) -> bytes:
    """Đóng gói PCM16 mono 16kHz thành file WAV chuẩn để lưu trữ và phát lại."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm16)
    return buffer.getvalue()


def extract_voiced_pcm16(
    pcm16: bytes,
    sample_rate: int = TARGET_SAMPLE_RATE,
    frame_ms: int = 30,
) -> tuple[bytes, float, float]:
    """Lọc khoảng lặng dài ở đầu/cuối/giữa để giữ vùng tiếng nói có ích."""
    if len(pcm16) < 2 or len(pcm16) % 2 != 0:
        raise InvalidVoiceSampleError("Dữ liệu PCM16 không hợp lệ.")
    samples = np.frombuffer(pcm16, dtype="<i2")
    frame_len = max(1, int(sample_rate * frame_ms / 1000))
    total_frames = len(samples) // frame_len
    if total_frames == 0:
        floats = samples.astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(floats * floats))) if floats.size else 0.0
        return pcm16, len(samples) / float(sample_rate), rms

    trimmed = samples[: total_frames * frame_len].reshape(total_frames, frame_len)
    floats = trimmed.astype(np.float32) / 32768.0
    frame_rms = np.sqrt(np.mean(floats * floats, axis=1))
    active = frame_rms >= MIN_FRAME_RMS
    if not np.any(active):
        overall_rms = float(np.sqrt(np.mean(floats * floats)))
        return b"", 0.0, overall_rms

    # Giữ thêm 1 khung lân cận để không cắt cụt đầu/cuối âm tiết.
    padded = active.copy()
    padded[1:] |= active[:-1]
    padded[:-1] |= active[1:]
    voiced_samples = trimmed[padded].reshape(-1)
    voiced_floats = voiced_samples.astype(np.float32) / 32768.0
    rms = float(np.sqrt(np.mean(voiced_floats * voiced_floats)))
    duration = len(voiced_samples) / float(sample_rate)
    return voiced_samples.astype("<i2").tobytes(), duration, rms


def slice_embedding_windows(
    voiced_pcm16: bytes,
    duration_seconds: float,
    rms: float,
    *,
    sample_rate: int = TARGET_SAMPLE_RATE,
    min_seconds: float = 3.0,
) -> list[bytes]:
    """Kiểm tra chất lượng mẫu và chia thành các cửa sổ 3.5s để trích xuất embedding."""
    if duration_seconds < min_seconds:
        raise InvalidVoiceSampleError(
            f"Giọng nói thu được quá ngắn ({duration_seconds:.1f}s). Cần ít nhất {min_seconds:.1f}s tiếng nói rõ."
        )
    if rms < MIN_SAMPLE_RMS:
        raise InvalidVoiceSampleError(
            "Âm lượng mẫu quá nhỏ hoặc chủ yếu là tiếng ồn nền. Vui lòng nói gần micro hơn."
        )

    samples = np.frombuffer(voiced_pcm16, dtype="<i2")
    win_samples = int(WINDOW_SECONDS * sample_rate)
    hop_samples = int(WINDOW_HOP_SECONDS * sample_rate)
    if len(samples) <= int(4.0 * sample_rate):
        return [voiced_pcm16]

    windows: list[bytes] = []
    pos = 0
    while pos + win_samples <= len(samples) and len(windows) < MAX_WINDOWS:
        windows.append(samples[pos : pos + win_samples].tobytes())
        pos += hop_samples

    tail_start = max(0, len(samples) - win_samples)
    if len(windows) < MAX_WINDOWS and (not windows or tail_start > pos - hop_samples + int(0.8 * sample_rate)):
        windows.append(samples[tail_start:].tobytes())
    return windows or [voiced_pcm16]


def compute_centroid_and_check_consistency(window_embeddings: list[list[float]]) -> list[float]:
    """Tính vector trung tâm chuẩn hóa L2 và kiểm tra độ nhất quán giữa các cửa sổ."""
    units = [unit_vector(vec) for vec in window_embeddings]
    valid = [vec for vec in units if vec is not None]
    if not valid:
        raise InvalidVoiceSampleError("Không trích xuất được đặc trưng giọng nói từ mẫu âm thanh.")
    dims = len(valid[0])
    summed = [sum(vec[i] for vec in valid) for i in range(dims)]
    centroid = unit_vector(summed)
    if centroid is None:
        raise InvalidVoiceSampleError("Vector đặc trưng giọng nói không hợp lệ.")
    if len(valid) >= 2:
        min_sim = min(cosine_similarity(vec, centroid) for vec in valid)
        if min_sim < MIN_CONSISTENCY_COSINE:
            raise InvalidVoiceSampleError(
                "Mẫu giọng không đồng nhất (có thể lẫn nhiều người nói hoặc tạp âm lớn). Vui lòng thu lại một mình."
            )
    return centroid


def merge_weighted_centroids(samples: list[tuple[list[float], float]]) -> tuple[list[float], float]:
    """Tổng hợp nhiều mẫu giọng thành một centroid chung theo trọng số thời lượng."""
    if not samples:
        raise InvalidVoiceSampleError("Cần ít nhất một mẫu giọng hợp lệ.")
    dims = len(samples[0][0])
    total_duration = 0.0
    accum = [0.0] * dims
    for vector, duration in samples:
        unit = unit_vector(vector)
        if unit is None or len(unit) != dims:
            continue
        weight = max(0.5, float(duration))
        total_duration += float(duration)
        for i in range(dims):
            accum[i] += unit[i] * weight
    centroid = unit_vector(accum)
    if centroid is None:
        raise InvalidVoiceSampleError("Không tổng hợp được vector trung tâm giọng nói.")
    return centroid, total_duration
