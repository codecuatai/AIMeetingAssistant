"""Xác minh dữ kiện và nguồn dẫn: agent."""

from collections.abc import Mapping
from typing import Protocol


class VerifierAgent(Protocol):
    """Định nghĩa giao diện cho verifier agent để thay thế adapter mà không đổi nghiệp vụ."""
    # Đối chiếu nội dung đề xuất với bằng chứng trước khi sử dụng.
    def verify(self, proposal: Mapping[str, object], transcript: str) -> Mapping[str, object]: ...
