"""Tạo bản tóm lược cho người tham gia muộn: agent."""

from collections.abc import Mapping
from typing import Protocol


class LateJoinerAgent(Protocol):
    """Định nghĩa giao diện cho late joiner agent để thay thế adapter mà không đổi nghiệp vụ."""
    # Tạo briefing từ dữ liệu đầu vào.
    def create_briefing(self, transcript: str, *, until_seconds: float) -> Mapping[str, object]: ...
