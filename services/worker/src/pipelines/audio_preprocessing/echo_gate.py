"""Tiền xử lý tín hiệu âm thanh: tiếng vọng gate."""

from math import sqrt
from statistics import mean


def pearson_correlation(left: list[float], right: list[float]) -> float:
    """Tính độ tương quan giữa hai chuỗi mẫu âm thanh."""
    if len(left) != len(right) or len(left) < 2:
        return 0.0
    left_mean, right_mean = mean(left), mean(right)
    numerator = sum((a - left_mean) * (b - right_mean) for a, b in zip(left, right, strict=True))
    left_norm = sqrt(sum((a - left_mean) ** 2 for a in left))
    right_norm = sqrt(sum((b - right_mean) ** 2 for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return numerator / (left_norm * right_norm)


def is_echo_frame(micro_rms: list[float], system_rms: list[float], threshold: float = 0.60) -> bool:
    """Xác định liệu tiếng vọng frame có thỏa điều kiện hay không."""
    return pearson_correlation(micro_rms, system_rms) >= threshold
