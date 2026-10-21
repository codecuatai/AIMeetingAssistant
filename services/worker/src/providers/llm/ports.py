"""Adapter mô hình ngôn ngữ; định nghĩa giao diện giữa nghiệp vụ và adapter."""

from collections.abc import Mapping, Sequence
from typing import Protocol


class StructuredLlmProvider(Protocol):
    """Định nghĩa giao diện cho structured mô hình ngôn ngữ nhà cung cấp để thay thế adapter mà không đổi nghiệp vụ."""
    # Xử lý generate cho structured mô hình ngôn ngữ nhà cung cấp.
    def generate(self, prompt: str, *, schema_name: str, context: Sequence[str]) -> Mapping[str, object]: ...
