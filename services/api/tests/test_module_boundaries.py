"""Kiểm thử hành vi API và miền: module boundaries."""

import pytest

from modules.meetings.lifecycle import InvalidMeetingTransition, MeetingStatus, transition
from modules.transcript.aliasing import assign_source_aliases


def test_meeting_lifecycle_rejects_invalid_transition() -> None:
    """Kiểm tra cuộc họp lifecycle rejects invalid transition theo hợp đồng của hệ thống."""
    with pytest.raises(InvalidMeetingTransition):
        transition(MeetingStatus.CREATED, MeetingStatus.EXPORTED)


def test_source_aliases_are_meeting_local_and_deterministic() -> None:
    """Kiểm tra nguồn aliases are cuộc họp cục bộ and deterministic theo hợp đồng của hệ thống."""
    assert assign_source_aliases(["utterance-a", "utterance-b"]) == {"utterance-a": "s1", "utterance-b": "s2"}
