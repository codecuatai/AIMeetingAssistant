"""Tiền xử lý tín hiệu âm thanh; định nghĩa giao diện giữa nghiệp vụ và adapter."""

from typing import Protocol


class AudioNormalizer(Protocol):
    """Định nghĩa giao diện cho âm thanh normalizer để thay thế adapter mà không đổi nghiệp vụ."""
    # Tạo kết quả chuẩn hóa từ dữ liệu đầu vào của âm thanh normalizer.
    def normalize(self, input_object_key: str, output_object_key: str) -> str: ...


class WaveformBuilder(Protocol):
    """Định nghĩa giao diện cho dạng sóng builder để thay thế adapter mà không đổi nghiệp vụ."""
    # Tạo kết quả build từ dữ liệu đầu vào của dạng sóng builder.
    def build(self, normalized_audio_object_key: str, peaks_object_key: str) -> str: ...
