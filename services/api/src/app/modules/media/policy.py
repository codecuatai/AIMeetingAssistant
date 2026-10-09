from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class UploadPolicy:
    max_bytes: int = 209_715_200
    allowed_extensions: frozenset[str] = frozenset({".wav", ".mp3", ".mp4", ".m4a"})


class InvalidUpload(ValueError):
    """Raised when an upload is not allowed by product policy."""


def validate_upload_size(byte_size: int, policy: UploadPolicy = UploadPolicy()) -> None:
    if byte_size <= 0 or byte_size > policy.max_bytes:
        raise InvalidUpload(f"upload size must be between 1 and {policy.max_bytes} bytes")


def validate_upload_filename(filename: str, policy: UploadPolicy = UploadPolicy()) -> None:
    extension = Path(filename).suffix.casefold()
    if extension not in policy.allowed_extensions:
        allowed = ", ".join(sorted(policy.allowed_extensions))
        raise InvalidUpload(f"file extension {extension or '<none>'} is not allowed; expected one of {allowed}")
