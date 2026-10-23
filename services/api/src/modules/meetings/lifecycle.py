"""Nghiệp vụ và hợp đồng cuộc họp; kiểm soát chuyển trạng thái cuộc họp."""

from enum import StrEnum


class MeetingStatus(StrEnum):
    """Định nghĩa cuộc họp trạng thái cho thành phần này."""
    CREATED = "CREATED"
    RECORDING = "RECORDING"
    UPLOADING = "UPLOADING"
    PROCESSING_SPEECH = "PROCESSING_SPEECH"
    ALIGNING_SPEAKERS = "ALIGNING_SPEAKERS"
    TRANSCRIPT_READY = "TRANSCRIPT_READY"
    EXTRACTING_LLM = "EXTRACTING_LLM"
    VERIFIED_READY = "VERIFIED_READY"
    EXPORTED = "EXPORTED"
    FAILED = "FAILED"


ALLOWED_TRANSITIONS: dict[MeetingStatus, frozenset[MeetingStatus]] = {
    MeetingStatus.CREATED: frozenset({MeetingStatus.RECORDING, MeetingStatus.UPLOADING}),
    MeetingStatus.RECORDING: frozenset({MeetingStatus.PROCESSING_SPEECH, MeetingStatus.FAILED}),
    MeetingStatus.UPLOADING: frozenset({MeetingStatus.PROCESSING_SPEECH, MeetingStatus.FAILED}),
    MeetingStatus.PROCESSING_SPEECH: frozenset({MeetingStatus.ALIGNING_SPEAKERS, MeetingStatus.FAILED}),
    MeetingStatus.ALIGNING_SPEAKERS: frozenset({MeetingStatus.TRANSCRIPT_READY, MeetingStatus.EXTRACTING_LLM, MeetingStatus.FAILED}),
    MeetingStatus.TRANSCRIPT_READY: frozenset({MeetingStatus.ALIGNING_SPEAKERS, MeetingStatus.EXTRACTING_LLM, MeetingStatus.FAILED}),
    MeetingStatus.EXTRACTING_LLM: frozenset({MeetingStatus.VERIFIED_READY, MeetingStatus.FAILED}),
    MeetingStatus.VERIFIED_READY: frozenset({MeetingStatus.EXPORTED, MeetingStatus.FAILED}),
    MeetingStatus.EXPORTED: frozenset(),
    MeetingStatus.FAILED: frozenset({MeetingStatus.PROCESSING_SPEECH, MeetingStatus.ALIGNING_SPEAKERS, MeetingStatus.EXTRACTING_LLM, MeetingStatus.TRANSCRIPT_READY}),
}


class InvalidMeetingTransition(ValueError):
    """Raised when a meeting lifecycle command is out of order."""


def transition(current: MeetingStatus, target: MeetingStatus) -> MeetingStatus:
    """Kiểm tra chuyển trạng thái cuộc họp và trả trạng thái mới."""
    if target not in ALLOWED_TRANSITIONS[current]:
        raise InvalidMeetingTransition(f"cannot transition meeting from {current} to {target}")
    return target
