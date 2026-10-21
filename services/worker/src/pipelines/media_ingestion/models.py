"""Kiểm tra và chuẩn hóa media đầu vào; định nghĩa kiểu dữ liệu và ràng buộc của miền."""

from dataclasses import dataclass
from enum import StrEnum


class MediaKind(StrEnum):
    """Định nghĩa tệp media kind cho thành phần này."""
    AUDIO = "AUDIO"
    VIDEO = "VIDEO"


@dataclass(frozen=True, slots=True)
class MediaValidationResult:
    """Biểu diễn tệp media validation kết quả và các trường dữ liệu liên quan."""
    media_kind: MediaKind
    detected_format: str
    byte_size: int


class InvalidMedia(ValueError):
    """Raised when bytes do not match an allowed media signature."""
