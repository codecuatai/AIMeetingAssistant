"""Kiểm tra và chuẩn hóa media đầu vào: validator."""

from pathlib import Path

from .models import InvalidMedia, MediaKind, MediaValidationResult

MAX_MEDIA_BYTES = 209_715_200

def detect_media_format(
    data: bytes,
    filename: str,
    *,
    max_bytes: int = MAX_MEDIA_BYTES,
    content_type: str | None = None,
) -> MediaValidationResult:
    """Phát hiện tệp media định dạng từ dữ liệu đầu vào."""
    if not data:
        raise InvalidMedia("media payload is empty")
    if len(data) > max_bytes:
        raise InvalidMedia(f"media payload exceeds the {max_bytes}-byte limit")

    extension = Path(filename).suffix.casefold()
    if extension == ".wav" and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return MediaValidationResult(MediaKind.AUDIO, "wav", len(data))
    if extension == ".mp3" and (data[:3] == b"ID3" or data[:2] in {b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"}):
        return MediaValidationResult(MediaKind.AUDIO, "mp3", len(data))
    if extension == ".webm" and data[:4] == b"\x1a\x45\xdf\xa3":
        media_kind = MediaKind.VIDEO if content_type and content_type.startswith("video/") else MediaKind.AUDIO
        return MediaValidationResult(media_kind, "webm", len(data))
    if extension == ".ogg" and data[:4] == b"OggS":
        return MediaValidationResult(MediaKind.AUDIO, "ogg", len(data))
    if extension in {".mp4", ".m4a"} and data[4:8] == b"ftyp":
        return MediaValidationResult(MediaKind.VIDEO if extension == ".mp4" else MediaKind.AUDIO, extension[1:], len(data))
    raise InvalidMedia(f"unsupported or invalid media signature for {filename}")
