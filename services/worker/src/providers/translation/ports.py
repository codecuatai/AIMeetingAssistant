"""Adapter dịch văn bản; định nghĩa giao diện giữa nghiệp vụ và adapter."""

from typing import Protocol


class TranslationProvider(Protocol):
    """Định nghĩa giao diện cho bản dịch nhà cung cấp để thay thế adapter mà không đổi nghiệp vụ."""
    # Chuyển văn bản sang ngôn ngữ đích theo provider đã cấu hình.
    def translate(self, text: str, *, source_language: str, target_language: str) -> str: ...
