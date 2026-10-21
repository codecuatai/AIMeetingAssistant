"""Hợp đồng dữ liệu cho bước trích xuất thông minh; định nghĩa giao diện giữa nghiệp vụ và adapter."""

from typing import Protocol


class DeadlineNormalizer(Protocol):
    """Định nghĩa giao diện cho hạn hoàn thành normalizer để thay thế adapter mà không đổi nghiệp vụ."""
    # Tạo kết quả chuẩn hóa từ dữ liệu đầu vào của hạn hoàn thành normalizer.
    def normalize(self, phrase: str, anchor_datetime: str) -> str | None: ...
