import pytest

from app.modules.media.policy import InvalidUpload, validate_upload_filename, validate_upload_size


def test_upload_policy_accepts_supported_media() -> None:
    validate_upload_filename("meeting.MP4")
    validate_upload_size(1024)


def test_upload_policy_rejects_unsupported_media() -> None:
    with pytest.raises(InvalidUpload):
        validate_upload_filename("notes.txt")
