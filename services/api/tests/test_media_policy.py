"""Kiểm thử hành vi API và miền: tệp media chính sách."""

import pytest

from modules.media.policy import InvalidUpload, validate_upload_filename, validate_upload_size


def test_upload_policy_accepts_supported_media() -> None:
    """Kiểm tra tệp tải lên chính sách accepts supported tệp media theo hợp đồng của hệ thống."""
    validate_upload_filename("meeting.MP4")
    validate_upload_size(1024)


def test_upload_policy_rejects_unsupported_media() -> None:
    """Kiểm tra tệp tải lên chính sách rejects unsupported tệp media theo hợp đồng của hệ thống."""
    with pytest.raises(InvalidUpload):
        validate_upload_filename("notes.txt")
