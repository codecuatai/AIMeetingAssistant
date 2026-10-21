"""Chính sách tiếp nhận media; áp dụng các ràng buộc nghiệp vụ."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class UploadPolicy:
    """Định nghĩa tệp tải lên chính sách cho thành phần này."""
    max_bytes: int = 209_715_200
    allowed_extensions: frozenset[str] = frozenset({".wav", ".mp3", ".mp4", ".m4a", ".webm", ".ogg"})


class InvalidUpload(ValueError):
    """Raised when an upload is not allowed by product policy."""


def validate_upload_size(byte_size: int, policy: UploadPolicy = UploadPolicy()) -> None:
    """Kiểm tra ràng buộc tệp tải lên kích thước và báo lỗi khi không hợp lệ."""
    if byte_size <= 0 or byte_size > policy.max_bytes:
        raise InvalidUpload(f"upload size must be between 1 and {policy.max_bytes} bytes")


def validate_upload_filename(filename: str, policy: UploadPolicy = UploadPolicy()) -> None:
    """Kiểm tra ràng buộc tệp tải lên tên tệp và báo lỗi khi không hợp lệ."""
    extension = Path(filename).suffix.casefold()
    if extension not in policy.allowed_extensions:
        allowed = ", ".join(sorted(policy.allowed_extensions))
        raise InvalidUpload(f"file extension {extension or '<none>'} is not allowed; expected one of {allowed}")


def validate_media_signature(data: bytes, filename: str) -> str:
    """Validate the small set of formats supported by the MVP upload path."""

    extension = Path(filename).suffix.casefold()
    if extension == ".wav" and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if extension == ".mp3" and (data[:3] == b"ID3" or data[:2] in {b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"}):
        return "mp3"
    if extension == ".webm" and data[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    if extension == ".ogg" and data[:4] == b"OggS":
        return "ogg"
    if extension in {".mp4", ".m4a"} and data[4:8] == b"ftyp":
        return extension[1:]
    raise InvalidUpload(f"unsupported or invalid media signature for {filename}")
