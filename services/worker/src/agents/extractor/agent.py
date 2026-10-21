"""Trích xuất thông tin cuộc họp từ bản chép lời: agent."""

from collections.abc import Mapping
from typing import Protocol


class ExtractorAgent(Protocol):
    """Định nghĩa giao diện cho extractor agent để thay thế adapter mà không đổi nghiệp vụ."""
    # Tạo kết quả extract từ dữ liệu đầu vào của extractor agent.
    def extract(self, transcript: str, *, schema_version: str) -> Mapping[str, object]: ...
