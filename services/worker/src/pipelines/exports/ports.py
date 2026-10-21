"""Tạo các định dạng xuất cuộc họp; định nghĩa giao diện giữa nghiệp vụ và adapter."""

from typing import Protocol


class Exporter(Protocol):
    """Định nghĩa giao diện cho exporter để thay thế adapter mà không đổi nghiệp vụ."""
    # Tạo kết quả render từ dữ liệu đầu vào của exporter.
    def render(self, meeting_id: str, format_name: str, output_object_key: str) -> str: ...
