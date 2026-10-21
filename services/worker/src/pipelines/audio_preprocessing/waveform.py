"""Tiền xử lý tín hiệu âm thanh: dạng sóng."""

from collections.abc import Sequence


def build_peaks(samples: Sequence[float], bucket_count: int = 2048) -> list[float]:
    """Create normalized waveform buckets without coupling the UI to raw media."""

    if bucket_count <= 0:
        raise ValueError("bucket_count must be positive")
    if not samples:
        return [0.0] * bucket_count

    peaks: list[float] = []
    for bucket in range(bucket_count):
        start = bucket * len(samples) // bucket_count
        end = max(start + 1, (bucket + 1) * len(samples) // bucket_count)
        values = samples[start:end]
        peaks.append(min(1.0, max(abs(value) for value in values)))
    return peaks
