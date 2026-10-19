from dataclasses import dataclass
from enum import StrEnum


class MediaKind(StrEnum):
    AUDIO = "AUDIO"
    VIDEO = "VIDEO"


@dataclass(frozen=True, slots=True)
class MediaValidationResult:
    media_kind: MediaKind
    detected_format: str
    byte_size: int


class InvalidMedia(ValueError):
    """Raised when bytes do not match an allowed media signature."""
